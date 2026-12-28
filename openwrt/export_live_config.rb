#!/usr/bin/env ruby
# frozen_string_literal: true

require 'yaml'

abort 'usage: ruby export_live_config.rb GPT_POOL NEW_CONFIG.yaml' unless ARGV.size==2
pool_dir=File.realpath(ARGV[0])
output=File.expand_path(ARGV[1])
root_dir=File.dirname(pool_dir)
runtime=YAML.safe_load_file(File.join(root_dir,'GPT-Merged.yaml'),aliases:true)
legacy=YAML.safe_load_file(File.join(pool_dir,'config.yaml'),aliases:true)
groups=legacy.fetch('service_groups').to_h { |name,choices| [name,{'choices'=>choices,'match'=>[]}] }
seen={}
previous=nil
routing=runtime.fetch('rules').filter_map do |rule|
  bits=rule.split(',')
  target=bits.last=='no-resolve' ? bits[-2] : bits.last
  unless groups.key?(target)
    previous=nil
    next rule
  end
  kind=bits[0]
  raise 'unsupported business rule syntax' unless %w[DOMAIN DOMAIN-SUFFIX GEOSITE IP-CIDR IP-CIDR6].include?(kind)
  groups[target]['match']<<{'type'=>kind,'value'=>bits[1]}
  next if previous==target
  raise 'a business group has noncontiguous rules' if seen[target]
  seen[target]=true
  previous=target
  {'group'=>target}
end
raise 'business rule missing' unless seen.keys.sort==groups.keys.sort

def uci(option)
  IO.popen(['uci','-q','get',option],err:File::NULL,&:read).strip
end

sections=IO.popen(%w[uci -q show openclash],&:read).lines
raise 'cannot read OpenClash subscriptions' unless $?.success?
sources=[{'directory'=>'./inputs'}]
sections.filter_map { |line| line[/\A(openclash\.[^.=]+)=config_subscribe\s*\z/,1] }.each do |section|
  next if %w[0 false no off].include?(uci(section+'.enabled').downcase)
  name=uci(section+'.name')
  next if name.match?(/glados|\Agpt-merged\z/i)
  url=uci(section+'.address')
  raise 'invalid subscription name or URL' unless name.match?(/\A[A-Za-z0-9._@-]+\z/) && url.match?(%r{\Ahttps?://[^\s]+\z})
  options=sections.filter_map { |line| line[/\A#{Regexp.escape(section)}\.([a-z0-9_]+)=/,1] }.uniq
  options-=%w[name address enabled profile_builder]
  sources<<{'name'=>name,'url'=>url,'openclash'=>options.to_h { |option| [option,uci(section+'.'+option)] }}
end
interval=Integer(uci('openclash.config.config_update_interval'))
raise 'invalid URL interval' unless interval.positive?
config={'sources'=>sources,'scan_seconds'=>5,'url_refresh_seconds'=>interval*60,
        'output_file'=>'./generated/GPT-Merged.live.yaml','groups'=>groups,'routing'=>routing}
File.open(output,File::WRONLY|File::CREAT|File::EXCL,0o600) { |f| YAML.dump(config,f) }
puts "Wrote private config with #{sources.size-1} URL references and #{runtime['rules'].size} ordered rules."
