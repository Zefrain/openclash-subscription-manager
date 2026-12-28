#!/usr/bin/env ruby
# frozen_string_literal: true

require 'yaml'

class ProfileBuilder
  BUILT_INS = %w[DIRECT REJECT REJECT-DROP PASS].freeze
  METADATA = %w[name sub_tag x-toolall-mihomo].freeze

  def initialize(config_path)
    @config_path = File.expand_path(config_path)
    @base = File.dirname(@config_path)
    @downloads = {}
  end

  def discover
    @config = YAML.safe_load_file(@config_path, aliases: false)
    @output = File.expand_path(@config.fetch('output_file'), @base)
    @inputs = {}
    @config.fetch('sources').each_with_index do |source, index|
      pool = source.fetch('pool', 'default')
      if source.key?('directory') && !source.key?('url')
        directory = File.realpath(File.expand_path(source.fetch('directory'), @base))
        target_dir = File.realpath(File.dirname(@output)) if File.directory?(File.dirname(@output))
        target_dir ||= File.dirname(@output)
        if target_dir == directory || target_dir.start_with?(directory + '/')
          raise 'output must be outside source directories'
        end
        pattern = source.fetch('pattern', '**/*.{yaml,yml}')
        raise 'pattern must stay inside the source directory' if pattern.start_with?('/') || pattern.split('/').include?('..')
        Dir.glob(pattern, base: directory).sort.each do |relative|
          path = File.join(directory, relative)
          next unless File.file?(path) && !File.symlink?(path)
          next unless File.realpath(path).start_with?(directory + '/')
          next if path == @config_path || path == @output
          add_input([:file, path], pool, relative)
        end
      elsif source.key?('url') && !source.key?('directory')
        add_input([:url, source.fetch('url')], pool, "URL source #{index + 1}")
      else
        raise 'each source needs a directory or a URL'
      end
    end
    @inputs
  end

  def add_input(key, pool, label)
    entry = (@inputs[key] ||= { pools: [], label: label })
    entry[:pools] |= [pool]
  end

  def signature
    discover
    [File.stat(@config_path).mtime.to_r, @inputs.keys.filter_map do |kind, path|
      if kind == :file
        stat = File.stat(path)
        [path, stat.ino, stat.mtime.to_r, stat.size]
      end
    end]
  end

  def download(text)
    now = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    saved = @downloads[text]
    return saved[:body] if saved && saved[:expires] > now

    raise 'unsupported URL scheme' unless text.match?(/\Ahttps?:\/\/[^\s]+\z/)
    redirect = text.start_with?('https:') ? '=https' : '=http,https'
    seconds = (@config.dig('download', 'timeout_seconds') || 15).to_s
    maximum = @config.dig('download', 'max_bytes') || 8_388_608
    proxy = @config.dig('download', 'proxy')
    args = ['curl', '-q', '--silent', '--fail', '--location', '--max-redirs', '3',
            '--proto', '=http,https', '--proto-redir', redirect, '--max-time', seconds,
            '--max-filesize', maximum.to_s, '--compressed', '--write-out', "\n%{http_code}",
            '--noproxy', proxy ? '' : '*', '--config', '-']
    raw = IO.popen(args, 'r+b', err: File::NULL) do |pipe|
      # Keep URLs with subscription tokens out of process arguments.
      settings = { 'url' => text, 'user-agent' => @config.dig('download', 'user_agent') || 'Clash.Meta' }
      settings['proxy'] = proxy if proxy
      settings.each do |key, value|
        raise 'invalid download setting' if value.match?(/[\r\n\x00]/)
        pipe.puts "#{key} = #{value.dump}"
      end
      pipe.close_write
      pipe.read(maximum + 80)
    end
    body, _, code = raw.rpartition("\n")
    raise 'subscription exceeds the configured size limit' if body.bytesize > maximum || $?.exitstatus == 63
    unless $?.success? && code.match?(/\A2\d\d\z/)
      raise "HTTP #{code}" if code.match?(/\A[345]\d\d\z/)
      raise 'subscription download failed'
    end
    body.force_encoding(Encoding::UTF_8)
    @downloads[text] = { body: body, expires: now + refresh_seconds }
    body
  end

  def read_nodes(bytes)
    value = YAML.safe_load(bytes, aliases: true)
    return nil unless value.is_a?(Hash) && value.key?('proxies')
    nodes = value.fetch('proxies')
    raise 'proxies must be an array' unless nodes.is_a?(Array)
    nodes
  rescue Psych::DisallowedClass => error
    raise unless error.message == 'Tried to load unspecified class: Symbol'
    # Psych interprets unquoted :port values as Ruby symbols. They are YAML
    # strings in Mihomo's listener metadata.
    stream = Psych.parse_stream(bytes)
    root = stream.children.first&.root
    raise unless root.is_a?(Psych::Nodes::Mapping)
    entries = root.children.each_slice(2).to_h { |key, value| [key.respond_to?(:value) ? key.value : nil, value] }
    listeners = [entries['external-controller']]
    if entries['dns'].is_a?(Psych::Nodes::Mapping)
      entry = entries['dns'].children.each_slice(2).find { |key, _| key.respond_to?(:value) && key.value == 'listen' }
      listeners << entry.last if entry
    end
    changed = listeners.select do |item|
      item.is_a?(Psych::Nodes::Scalar) && item.tag.nil? && item.plain && item.value.match?(/\A:\d{1,5}\z/)
    end
    raise if changed.empty?
    changed.each do |item|
      item.style = Psych::Nodes::Scalar::DOUBLE_QUOTED
      item.plain = false
      item.quoted = true
    end
    value = YAML.safe_load(stream.to_yaml, aliases: true)
    return nil unless value.is_a?(Hash) && value.key?('proxies')
    nodes = value.fetch('proxies')
    raise 'proxies must be an array' unless nodes.is_a?(Array)
    nodes
  end

  def merge(group_names)
    by_connection = {}
    names = (BUILT_INS + group_names).to_h { |name| [name, true] }
    @inputs.each do |(kind, location), entry|
      original = kind == :file ? File.read(location) : download(location)
      nodes = read_nodes(original)
      raise 'URL response has no proxies array' if kind == :url && (nodes.nil? || nodes.empty?)
      next if nodes.nil?
      nodes.each do |node|
        raise 'invalid proxy definition' unless node.is_a?(Hash) && node['name'].is_a?(String) && !node['name'].empty? && node['type'].is_a?(String)
        key = node.reject { |field, _| METADATA.include?(field) }
        proxy, pools = by_connection[key] ||= begin
          name = node.fetch('name')
          original_name = name
          suffix = 2
          while names[name]
            name = "#{original_name} (#{suffix})"
            suffix += 1
          end
          names[name] = true
          [node.merge('name' => name), []]
        end
        pools.replace(pools | entry[:pools])
      end
    rescue StandardError => error
      message = error.is_a?(Psych::Exception) ? error.class.name : error.message
      # Network exceptions can contain a signed URL or server credentials.
      message = error.class.name if kind == :url && !message.match?(/\A(?:HTTP \d{3}|unsupported URL scheme|subscription download failed|subscription exceeds the configured size limit|URL response has no proxies array|invalid proxy definition)\z/)
      raise "#{entry[:label]}: #{message}"
    end
    raise 'no nodes found in inputs' if by_connection.empty?
    by_connection.values
  end

  def clean_target(value)
    raise 'invalid rule value' unless value.is_a?(String) && !value.empty? && !value.match?(/[,\r\n]/)
    value
  end

  def address_rule(value, group)
    input = clean_target(value)
    python = "import ipaddress,sys; p=ipaddress.ip_network(sys.argv[1],strict=False); " \
             "print(('IP-CIDR' if p.version==4 else 'IP-CIDR6')+','+p.with_prefixlen)"
    normalized = IO.popen(['python3', '-B', '-c', python, input], err: File::NULL, &:read).strip
    raise 'invalid IP address or prefix' unless $?.success?
    "#{normalized},#{group},no-resolve"
  end

  def render
    groups = @config.fetch('groups')
    nodes = merge(groups.keys)
    known = BUILT_INS + groups.keys + nodes.map { |node, _| node.fetch('name') }
    rules = []
    out = groups.map do |name, specification|
      name = clean_target(name)
      members = specification.fetch('choices', []).dup
      if specification.key?('pools')
        pools = specification.fetch('pools')
        members += nodes.filter_map { |node, labels| node.fetch('name') unless (pools & labels).empty? }
      end
      raise "empty or invalid group #{name}" if members.empty? || members.include?(name) || !(members - known).empty?
      specification.fetch('domains', []).each { |domain| rules << "DOMAIN-SUFFIX,#{clean_target(domain)},#{name}" }
      specification.fetch('exact_domains', []).each { |domain| rules << "DOMAIN,#{clean_target(domain)},#{name}" }
      specification.fetch('geosites', []).each { |site| rules << "GEOSITE,#{clean_target(site)},#{name}" }
      (specification.fetch('cidrs', []) + specification.fetch('ips', [])).each do |address|
        rules << address_rule(address, name)
      end
      { 'name' => name, 'type' => specification.fetch('type', 'select'), 'proxies' => members.uniq }
        .merge(specification.fetch('health_check', {}).slice('url', 'interval', 'lazy', 'timeout', 'expected-status', 'tolerance'))
    end
    target = clean_target(@config.fetch('default_target', 'DIRECT'))
    raise 'unknown default target' unless known.include?(target)
    rules << "MATCH,#{target}"
    @config.fetch('mihomo', {}).merge('proxies' => nodes.map(&:first), 'proxy-groups' => out, 'rules' => rules)
  end

  def build
    before = signature
    result = render
    expected_output = @output
    raise 'inputs changed while building' unless signature == before && @output == expected_output
    path = @output
    directory = File.dirname(path)
    raise 'could not create output directory' unless system('mkdir', '-p', '-m', '700', directory)
    temporary = IO.popen(['mktemp', File.join(directory, '.profile-XXXXXXXX')], &:read).strip
    raise 'could not create temporary output' unless $?.success? && !temporary.empty?
    File.open(temporary, 'w') { |f| f.write(YAML.dump(result)); f.flush; f.fsync }
    verify(temporary)
    raise 'inputs changed while validating' unless signature == before && @output == expected_output
    File.rename(temporary, path)
    warn "generated #{result['proxies'].size} nodes, #{result['proxy-groups'].size} groups, #{result['rules'].size} rules"
  ensure
    File.unlink(temporary) if temporary && !temporary.empty? && File.exist?(temporary)
  end

  def refresh_seconds
    @config.fetch('url_refresh_seconds', 3600)
  end

  def verify(file)
    check = @config['validation']
    return unless check
    binary = File.expand_path(check.fetch('mihomo'), @base)
    directory = File.expand_path(check.fetch('data_directory'), @base)
    ok = system(binary, '-t', '-d', directory, '-f', file, out: File::NULL, err: File::NULL)
    raise 'Mihomo rejected the generated configuration' unless ok
  end

  def watch
    last_seen = nil
    next_refresh = 0
    loop do
      begin
        current = signature
        now = Process.clock_gettime(Process::CLOCK_MONOTONIC)
        if last_seen != current || (@inputs.keys.any? { |kind, _| kind == :url } && now >= next_refresh)
          last_seen = current
          next_refresh = now + refresh_seconds
          build
        end
      rescue StandardError => error
        warn "generation deferred: #{error.message}"
      end
      sleep(@config&.fetch('scan_seconds', 5) || 5)
    end
  end
end

if $PROGRAM_NAME == __FILE__
  unless ARGV.length.between?(1, 2) && (ARGV.length == 1 || ARGV[1] == '--watch')
    abort 'usage: ruby build.rb CONFIG.yaml [--watch]'
  end
  File.umask(0o077)
  builder = ProfileBuilder.new(ARGV[0])
  begin
    ARGV[1] == '--watch' ? builder.watch : builder.build
  rescue StandardError => error
    abort error.message
  end
end
