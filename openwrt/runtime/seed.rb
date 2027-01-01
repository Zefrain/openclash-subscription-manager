# frozen_string_literal: true

require_relative 'profile'
require_relative 'policy'

abort 'usage: seed.rb PRIVATE_CONFIG.yaml' unless ARGV.length == 1
path = File.expand_path(ARGV.fetch(0))
settings = read_conf(path)
builder = ProfileBuilder.new(path)
source_paths = builder.discover

current = []
require 'yaml'
# Each URL is requested through the existing downloader in the builder.
# Keep the source labels distinct when checking regional conflicts.
documents = source_paths.map do |(kind, location), source|
  bytes = kind == :file ? File.binread(location) : builder.download(location)
  [source.fetch(:label), bytes]
end

# The merge worker already owns node identity, country screening and conflicts.
merge_documents(current, documents, {})
raise 'no region-eligible seed nodes' if current.empty?

config = settings.fetch('mihomo', {}).merge(
  'mode' => 'rule',
  'proxies' => current,
  'proxy-groups' => [
    { 'name'=>'🚀 节点选择', 'type'=>'select', 'proxies'=>['♻️ 自动选择','🎯 直连模式'] },
    { 'name'=>'♻️ 自动选择', 'type'=>'fallback', 'proxies'=>[] },
    { 'name'=>'🎯 直连模式', 'type'=>'select', 'proxies'=>['DIRECT'] },
    { 'name'=>'优先线路检测', 'type'=>'fallback', 'hidden'=>true, 'proxies'=>[] }
  ],
  'rules' => ['MATCH,🚀 节点选择']
)
update_groups(config)
atomic(TARGET,dump_profile(config))
atomic(LEDGER,YAML.dump([]))
runtime = LiveConfig.new(path).apply(render(read_conf(TARGET)))
atomic(File.join(ROOT,'GPT-Merged.yaml'),YAML.dump(runtime))
puts "seeded #{current.size} region-eligible nodes and #{runtime['rules'].size} runtime rules"
