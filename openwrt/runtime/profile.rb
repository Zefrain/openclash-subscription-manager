require 'yaml'

def read_conf(f)
  YAML.safe_load(File.read(f), aliases: true)
end

def dump_profile(config)
  emitter = Psych::Visitors::YAMLTree.create
  emitter << config
  tree = emitter.tree
  field = lambda do |mapping, name|
    next unless mapping.is_a?(Psych::Nodes::Mapping)
    mapping.children.each_slice(2).find { |key, _| key.is_a?(Psych::Nodes::Scalar) && key.value == name }&.last
  end
  proxies = field.call(tree.children.first.root, 'proxies')
  if proxies.is_a?(Psych::Nodes::Sequence)
    proxies.children.each do |proxy|
      short_id = field.call(field.call(proxy, 'reality-opts'), 'short-id')
      # Go YAML reads a plain hex string such as 12e3 as scientific notation.
      next unless short_id.is_a?(Psych::Nodes::Scalar) && short_id.plain &&
                  short_id.value.match?(/\A[0-9]+[eE][0-9]+\z/)
      short_id.style = Psych::Nodes::Scalar::DOUBLE_QUOTED
      short_id.plain = false
      short_id.quoted = true
    end
  end
  tree.yaml
end

def store(f,d)
  File.open(f,File::WRONLY|File::EXCL|File::CREAT,0600){|io|
    io.write(dump_profile(d))
    io.flush
    io.fsync
  }
end


HOME=File.expand_path(__dir__)
ROOT=File.dirname(HOME)
TARGET=File.join(ROOT,'config','GPT-Merged.yaml')
LEDGER=File.join(HOME,'observations.yaml')
File.umask(0077)

def atomic(f,body)
  tmp=f+'.writing'
  File.open(tmp,'wb',0600){|io|io.write(body);io.flush;io.fsync}
  File.rename(tmp,f)
end

def nodes(d)
  a=d.fetch('proxies')
  raise 'unsupported input' if a.empty? || d['proxy-providers'] || a.any?{|p|p['dialer-proxy'] || !p['server']}
  a
end

def prepare(source,dest,arg)
  cfg=read_conf(source)
  all=nodes(cfg)
  names=all.map{|n|n['name']}
  pool=cfg.fetch('proxy-groups').find{|g|g['name']=='♻️ 自动选择'}
  raise 'invalid pool' unless names.uniq==names && pool['proxies'].sort==names.sort
  ports=arg.split(',').map{|x|Integer(x)}
  ordered=pool['proxies'].each_with_index.to_h
  # Probe priority routes first, keeping results indexed by the source file.
  all.each_index.sort_by{|i|ordered.fetch(names[i])}.each_slice(ports.size).with_index do |ids,b|
    proxies=ids.map{|i|all[i].merge('name'=>"n#{i}")}
    listeners=ids.each_with_index.map{|i,j|
      {'name'=>"in#{i}",'type'=>'http','listen'=>'127.0.0.1','port'=>ports[j],'proxy'=>"n#{i}"}
    }
    store(File.join(dest,"#{b}.yaml"),{'mode'=>'rule','allow-lan'=>false,'log-level'=>'silent',
      'listeners'=>listeners,'proxies'=>proxies,'rules'=>['MATCH,REJECT'],
      'profile'=>{'store-selected'=>false}})
    puts ids.join(',')
  end
end

# Node identity includes authentication, endpoint and transport. Exclude labels and client preferences.
def link(p)
  a=p.reject{|k,v|%w[name sub_tag x-toolall-mihomo udp tfo client-fingerprint skip-cert-verify packet-encoding xudp ip-version udp-over-tcp idle-session-check-interval idle-session-timeout min-idle-session up down].include?(k)}
  a["server"]=a.fetch("server").downcase
  a['port']=Integer(a.fetch('port').to_s,10)
  a.delete('network') if ["tcp","raw",""].include?(a["network"].to_s)
  a.delete("tls") if a["tls"]==false
  a.delete("alterId") if a["alterId"].to_s=="0"
  a.delete("flow") if a["flow"]==""
  a.delete("encryption") if ["none",""].include?(a["encryption"]) && a["type"]=="vless"
  if %w[vless vmess].include?(a["type"])
    a["servername"]=a.delete("sni") if a.key?("sni") && !a.key?("servername")
    a.delete("sni") if a["sni"]==a["servername"]
    a.delete("servername") if !a["tls"] && !a["reality-opts"]
  elsif %w[hysteria2 hysteria trojan anytls].include?(a["type"])
    a["sni"]=a.delete("servername") if a.key?("servername") && !a.key?("sni")
    a.delete("servername") if a["sni"]==a["servername"]
    a.delete("tls") if a["tls"]==true
  end
  %w[sni servername].each do |k|
    a.delete(k) if a[k].to_s.empty?
    a[k]=a[k].downcase if a[k].is_a?(String)
  end
  a
end

def project_config
  require_relative 'profile-builder/live_config'
  LiveConfig.new(File.join(HOME,'profile-builder','config.yaml'))
end

def enabled_sources
  project_config.url_sources.keys
end

def inbox(sources)
  files={}
  sources.each do |name|
    f=File.join(ROOT,'config',name+'.yaml')
    if File.file?(f)
      raise 'symlink' if File.symlink?(f)
      files[f]=File.binread(f)
    end
  end
  project_config.directory_paths.each { |path| files[path] = File.binread(path) }
  files
end

def parse_subscription(contents)
  YAML.safe_load(contents, aliases: true)
rescue Psych::DisallowedClass => error
  raise unless error.message == 'Tried to load unspecified class: Symbol'
  stream = Psych.parse_stream(contents)
  document = stream.children.first
  mapping = document.root
  raise unless mapping.is_a?(Psych::Nodes::Mapping)
  fields = mapping.children.each_slice(2).to_h { |key, value| [key.respond_to?(:value) ? key.value : nil, value] }
  listeners = [fields['external-controller']]
  dns = fields['dns']
  if dns.is_a?(Psych::Nodes::Mapping)
    listen = dns.children.each_slice(2).find { |key, _| key.respond_to?(:value) && key.value == 'listen' }
    listeners << listen.last if listen
  end
  port_only = listeners.select do |field|
    field.is_a?(Psych::Nodes::Scalar) && field.tag.nil? && field.plain && field.value.match?(/\A:\d{1,5}\z/)
  end
  raise if port_only.empty?
  # Mihomo accepts :port as a string. Psych 5 treats the unquoted spelling as a Symbol.
  port_only.each { |field| field.style = Psych::Nodes::Scalar::DOUBLE_QUOTED; field.plain = false; field.quoted = true }
  YAML.safe_load(stream.to_yaml, aliases: true)
end

def merge(all,inputs,records,sources)
  # Resolve all current labels together. A single source may disagree with another.
  documents=sources.filter_map do |tag|
    path=File.join(ROOT,'config',tag+'.yaml')
    archived=File.join(HOME,'sources',tag+'.yaml.bak')
    next unless inputs.key?(path) || File.file?(archived)
    [tag,inputs.fetch(path){File.binread(archived)}]
  end
  inputs.each do |path,bytes|
    next if File.dirname(path)==File.join(ROOT,'config')
    documents << [File.basename(path,File.extname(path)),bytes]
  end
  merge_documents(all,documents,records)
end

def merge_documents(all,documents,records)
  require_relative 'regions'
  candidates=Hash.new{|h,k|h[k]=[]}
  documents.each do |tag,bytes|
    doc=parse_subscription(bytes.dup.force_encoding('UTF-8'))
    nodes(doc).each do |p|
      next if p.fetch('name').match?(/\A(?:节点日期[:：]|说明-|停止更新，进群|请加电报群|免费VPN[:：]|电报群[:：]|\d+元老牌专线机场[:：])/)
      next if p['server']=='do.not.use.this.node'
      candidates[link(p)]<<[tag,p]
    end
  end
  all.reject!{|p|records.dig(link(p),'reason')}
  present=all.to_h{|p|[link(p),true]}
  names=all.to_h{|p|[p.fetch('name'),true]}
  count=candidates.values.sum(&:size)
  candidates.delete_if{|k,_|present[k] || records.dig(k,'reason')}
  geo=geo_lookup(candidates.values.map{|v|v.first.last['server']})
  added=Hash.new(0)
  rejected=Hash.new(0)
  candidates.each do |k,rows|
    tag,p=rows.min_by{|s,v|[v['skip-cert-verify']==true ? 1 : 0,v['udp'] ? 0 : 1,v['client-fingerprint'] ? 0 : 1]}
    marks=rows.flat_map{|s,x|labels(x['name'])}.uniq
    ip=geo.fetch(p['server'],[])
    if (marks+ip).empty? || !((marks+ip)-ALLOW).empty?
      rejected[(marks+ip).empty? ? 'unknown' : 'region']+=1
      next
    end
    name=p.fetch('name')
    name="#{ip.first} [GeoIP] #{name}" if marks.empty?
    name="#{marks.first} #{name}" if !marks.empty? && labels(name).empty?
    base=name
    suffix=1
    while names[name] || ['DIRECT','REJECT','GLOBAL','PASS','COMPATIBLE','🚀 节点选择','♻️ 自动选择','🎯 直连模式','优先线路检测'].include?(name)
      name="#{base} [#{tag} #{suffix}]"
      suffix+=1
    end
    names[name]=true
    all<<p.merge('name'=>name)
    added[tag]+=1
  end
  puts "sources=#{documents.size} incoming=#{count} duplicate_or_retired=#{count-candidates.size} added=#{added.inspect} excluded=#{rejected.inspect}"
end

# 'last' is the start time of the last recorded hourly batch. Never infer
# ordering from a mixture of successes and failures in older totals.
def recent(row,slot)
  return '' unless row && row['last']
  previous=row['last']/3600
  gap=slot-previous
  return '' if gap<0 || gap>=24
  history=row['window']
  if !history
    total=row['ok']+row['fail']+row['unknown']
    contiguous=(previous-row['first']/3600+1)==total
    history=contiguous && total==row['ok'] ? ('S'*[total,24].min) : ''
  end
  (history+('?'*gap)).chars.last(24).join
end

def record(all,records,path)
  settings=project_config.detection
  raw=File.read(path).split
  started,ended=raw.first(2).map(&:to_i)
  flags=raw.fetch(2)
  src=nodes(read_conf(File.join(File.dirname(path),'input.yaml')))
  raise 'bad result' unless flags.size==src.size && flags.match?(/\A[SF?]+\z/) && started>0 && ended>=started && ended<=Time.now.to_i+5
  active=all.to_h{|p|[link(p),true]}
  valid=src.each_with_index.any?{|p,i|flags[i]=='S' && active[link(p)]}
  retired=0
  src.each_with_index do |p,i|
    k=link(p)
    next unless active[k]
    row=(records[k]||={'node'=>k,'first'=>started,'ok'=>0,'fail'=>0,'unknown'=>0})
    next if row['reason'] || row.fetch('last',0)/3600>=started/3600
    flag=valid ? flags[i] : '?'
    row['window']=(recent(row,started/3600-1)+flag).chars.last(24).join
    row['last']=started
    field={'S'=>'ok','F'=>'fail','?'=>'unknown'}.fetch(flag)
    row[field]+=1
    if flag=='F' && row['ok']==0 && row['fail']>=settings['definite_failures'] &&
       ended-row['first']>=settings['hours_before_retirement']*3600
      row['reason']='never-connected'
      retired+=1
    end
  end
  puts "samples=#{src.size} valid=#{valid} success=#{flags.count('S')} failure=#{valid ? flags.count('F') : 0} unknown=#{valid ? flags.count('?') : flags.size} delete_plan=#{retired}"
  all.reject!{|p|records.dig(link(p),'reason')}
end

def update_groups(cfg)
  names=nodes(cfg).map{|p|p['name']}
  groups=cfg.fetch('proxy-groups')
  main,pool,direct,fast=groups
  raise 'changed group structure' unless groups.map{|g|g['name']}==['🚀 节点选择','♻️ 自动选择','🎯 直连模式','优先线路检测'] &&
    main['proxies'].first(2)==[pool['name'],direct['name']] && direct['proxies']==['DIRECT']
  raise 'duplicate node' unless names.uniq==names && cfg['proxies'].map{|p|link(p)}.uniq.size==names.size
  main['proxies']=[pool['name'],direct['name']]+names
  pool['proxies']=(pool['proxies']&names)|names
  fast['proxies']&=names
  fast['proxies']=pool['proxies'].first(1) if fast['proxies'].empty?
  puts "total=#{names.size} auto=#{pool['proxies'].size} priority=#{fast['proxies'].size}"
end

def run(mode,arg)
  if mode=='prepare'
    prepare(ARGV.fetch(1),ARGV.fetch(2),ARGV.fetch(3))
    return
  end
  raise 'bad mode' unless %w[preview sync record].include?(mode)
  File.open(File.join(HOME,'writer.lock'),'a',0600) do |lock|
    lock.flock(File::LOCK_EX)
    raise 'missing ledger; initialize the managed profile first' unless File.file?(LEDGER)
    if mode=='sync'
      selected=IO.popen(['uci','-q','get','openclash.config.config_path'], &:read).strip
      return unless selected==TARGET
    end
    enabled=mode=='record' ? [] : enabled_sources
    sources=mode=='record' ? {} : inbox(enabled)
    return if mode=='sync' && sources.empty?
    original=File.binread(TARGET)
    cfg=YAML.safe_load(original.dup.force_encoding('UTF-8'),aliases:true)
    all=nodes(cfg)
    records=read_conf(LEDGER).to_h{|r|[r['node'],r]}
    old=all.dup
    if mode=='record'
      record(all,records,arg)
    else
      merge(all,sources,records,enabled)
    end
    update_groups(cfg)
    dest=File.join(HOME,'candidate.yaml')
    changed=old!=all
    if changed
      atomic(dest,dump_profile(cfg))
      raise 'roundtrip' unless read_conf(dest)==cfg
      ok=system(File.join(ROOT,'clash'),'-t','-d',ROOT,'-f',dest,out:File::NULL,err:File::NULL)
      raise 'Mihomo rejected candidate' unless ok
      puts 'mihomo=pass'
    end
    return if mode=='preview'
    raise 'concurrent profile write' unless File.binread(TARGET)==original
    raise 'source updated during merge' unless sources.all?{|f,bytes|File.binread(f)==bytes}
    atomic(LEDGER,YAML.dump(records.values)) if mode=='record'
    if changed
      atomic(File.join(HOME,'previous.bak'),original)
      raise 'concurrent profile write' unless File.binread(TARGET)==original
      File.rename(dest,TARGET)
      raise 'published file mismatch' unless read_conf(TARGET)==cfg
    end
    archived=0
    sources.each do |f,bytes|
      next unless File.dirname(f)==File.join(ROOT,'config')
      next unless File.file?(f) && File.binread(f)==bytes
      backup=File.join(HOME,'sources',File.basename(f)+'.bak')
      File.rename(f,backup)
      File.chmod(0600,backup)
      archived+=1
      if File.binread(backup)!=bytes
        File.rename(backup,f) unless File.exist?(f)
        raise 'source changed during archive'
      end
    end
    puts "changed=#{changed} archived=#{archived}"
    if changed || mode=='record'
      atomic(File.join(HOME,'refresh-needed'),"1\n")
    end
    changed || mode=='record'
  end
end

begin
  if $PROGRAM_NAME==__FILE__
    run(ARGV[0],ARGV[1])
    if %w[sync record].include?(ARGV[0]) && File.exist?(File.join(HOME,'refresh-needed'))
      unless system('/usr/bin/python3','-B',File.join(HOME,'services.py'),'refresh')
        warn 'provider refresh pending; files and probe records retained'
        system('/usr/bin/logger','-t','gpt-merge','Provider refresh failed; retry pending')
        exit 1
      end
    end
  end
rescue StandardError=>e
  warn "pool failure #{e.class} line #{e.backtrace.first.split(':')[1]}"
  exit 1
end
