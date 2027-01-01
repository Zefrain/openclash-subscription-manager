# frozen_string_literal: true

require_relative 'build'
require 'yaml'

# The live adapter keeps existing providers and node lifecycle management.
class LiveConfig
  def initialize(path)
    @path = File.expand_path(path)
    @config = YAML.safe_load_file(@path, aliases: false)
  end

  def url_sources
    names = {}
    @config.fetch('sources').each do |source|
      next unless source.key?('url')
      name = source.fetch('name')
      raise 'invalid subscription name' unless name.is_a?(String) &&
        name.match?(/\A[A-Za-z0-9._@-]+\z/) && !name.match?(/\Agpt-merged\z/i)
      url = source.fetch('url')
      raise 'invalid subscription URL' unless url.is_a?(String) && url.match?(%r{\Ahttps?://[^\s]+\z})
      raise "duplicate subscription #{name}" if names.key?(name)
      names[name] = source
    end
    names
  end

  def directory_paths
    ProfileBuilder.new(@path).discover.filter_map { |(kind, path), _value| path if kind == :file }
  end

  def scan_seconds
    @config.fetch('scan_seconds', 5)
  end

  def detection
    defaults = {
      'batch_size' => 96, 'workers' => 12, 'hours_before_retirement' => 168,
      'definite_failures' => 168, 'hot_pool_size' => 10, 'hourly_minute' => 57,
      'video_stall_mbps' => 2, 'video_switch_cooldown_seconds' => 300
    }
    limits = {
      'batch_size' => 1..192, 'workers' => 1..24, 'hours_before_retirement' => 168..8760,
      'definite_failures' => 168..8760, 'hot_pool_size' => 5..30, 'hourly_minute' => 0..59,
      'video_stall_mbps' => 1..35, 'video_switch_cooldown_seconds' => 120..3600
    }
    values = defaults.merge(@config.fetch('detection', {}))
    unless values.keys.sort == defaults.keys.sort &&
           values.all? { |key, value| value.is_a?(Integer) && limits.fetch(key).cover?(value) } &&
           values['workers'] <= values['batch_size']
      raise 'invalid detection settings'
    end
    values
  end

  def apply(base)
    selectors = base.fetch('proxy-groups').to_h { |group| [group.fetch('name'), group] }
    definitions = @config.fetch('groups')
    rules = ProfileBuilder.new(@path)
    definitions.each do |name, definition|
      rules.clean_target(name)
      choices = definition.fetch('choices')
      unless choices.is_a?(Array) && !choices.empty? && choices.uniq == choices &&
             choices.all? { |choice| choice != name && (choice == 'DIRECT' || selectors.key?(choice)) }
        raise "invalid choices for #{name}"
      end
      group = selectors.fetch(name) { base.fetch('proxy-groups') << (selectors[name] = { 'name' => name, 'type' => 'select' }); selectors[name] }
      raise "expected a selector for #{name}" unless group['type'] == 'select'
      group.delete('use')
      group['proxies'] = choices
    end
    base['rules'] = @config.fetch('routing').flat_map do |entry|
      next entry if entry.is_a?(String)
      name = entry.fetch('group')
      definition = definitions.fetch(name)
      definition.fetch('match').map do |match|
        kind = match.fetch('type')
        value = rules.clean_target(match.fetch('value'))
        case kind
        when 'DOMAIN', 'DOMAIN-SUFFIX', 'GEOSITE'
          "#{kind},#{value},#{name}"
        when 'IP-CIDR', 'IP-CIDR6'
          row = rules.address_rule(value, name)
          raise "rule family mismatch for #{name}" unless row.start_with?(kind + ',')
          row
        else
          raise "unsupported service match for #{name}"
        end
      end
    end
    base
  end

  def reconcile_subscriptions
    sources = url_sources
    keys = IO.popen(['uci', '-q', 'show', 'openclash'], &:read).lines
    raise 'could not inspect subscription projection' unless $?.success?
    sections = keys.filter_map { |line| line[/\A(openclash\.[^.=]+)=config_subscribe\s*\z/, 1] }
    existing = sections.to_h { |section| [uci(section + '.name'), section] }
    raise 'duplicate OpenClash subscription names' unless sections.length == existing.size
    changes = []
    sources.each do |name, source|
      section = existing[name]
      if section.nil?
        slot = 'profile_builder_' + name.downcase.gsub(/[^a-z0-9]/, '_')
        section = 'openclash.' + slot
        raise "subscription key collision for #{name}" unless uci(section).empty? &&
                                                                   !changes.any? { |key, _| key == section }
        changes << [section, 'config_subscribe']
      end
      options = source.fetch('openclash', {})
      unless options.is_a?(Hash) && options.keys.all? { |key| key.match?(/\A[a-z][a-z0-9_]*\z/) } &&
             (options.keys & %w[name address enabled profile_builder]).empty?
        raise "invalid downloader options for #{name}"
      end
      wanted = { 'sub_convert' => '0' }.merge(options).merge(
        'name' => name, 'address' => source.fetch('url'), 'enabled' => '1', 'profile_builder' => '1'
      )
      wanted.each do |key, value|
        full = section + '.' + key
        text = value.to_s
        changes << [full, text] unless uci(full) == text
      end
      # Remove only this project's previously declared optional settings.
      if uci(section + '.profile_builder') == '1'
        keys.filter_map { |line| line[/\A#{Regexp.escape(section)}\.([a-z0-9_]+)=/, 1] }.uniq.each do |key|
          changes << [section + '.' + key, nil] unless wanted.key?(key)
        end
      end
    end
    existing.each do |name, section|
      next if sources.key?(name) || uci(section + '.enabled') == '0'
      raise 'enabled URL is outside project configuration' unless uci(section + '.profile_builder') == '1'
      changes << [section + '.enabled', '0']
    end
    interval = Integer(@config.fetch('url_refresh_seconds', 3600))
    raise 'URL interval must use positive whole minutes' unless interval >= 60 && (interval % 60).zero?
    key = 'openclash.config.config_update_interval'
    changes << [key, (interval / 60).to_s] unless uci(key) == (interval / 60).to_s
    return if changes.empty?
    raise 'unsaved OpenClash edits' unless IO.popen(['uci', '-q', 'changes', 'openclash'], &:read).strip.empty?
    batch = changes.map do |option, value|
      next "delete #{option}" if value.nil?
      raise 'unexpected newline in downloader configuration' if value.match?(/[\r\n\x00]/)
      escaped = value.gsub("'") { "'\\''" }
      "set #{option}='#{escaped}'"
    end.join("\n") + "\n"
    begin
      IO.popen(['uci', '-q', 'batch'], 'w', out: File::NULL, err: File::NULL) { |io| io.write(batch) }
      raise 'could not stage subscription projection' unless $?.success?
      raise 'could not commit subscription projection' unless system('uci', 'commit', 'openclash', out: File::NULL, err: File::NULL)
    rescue StandardError
      changes.each { |key, _| system('uci', '-q', 'revert', key, out: File::NULL, err: File::NULL) }
      raise
    end
    warn "URL projection verified for #{sources.length} subscriptions"
  end

  def uci(key)
    IO.popen(['uci', '-q', 'get', key], err: File::NULL, &:read).strip
  end
end
