# Build Mihomo file providers from the authoritative merged profile. No node
# credentials leave the router through stdout.
require_relative 'profile'

require_relative 'profile-builder/live_config'

def general_auto(config)
  url='https://www.google.com/'
  check={'enable'=>true,'url'=>url,'expected-status'=>'200','interval'=>60,'lazy'=>false,'timeout'=>8000}
  config.fetch('proxy-providers')['Google-Hot']={'type'=>'file','path'=>'./proxy_provider/Google-Hot.yaml','health-check'=>check}
  group=config.fetch('proxy-groups').find{|g|g['name']=='♻️ 自动选择'}
  raise 'unrecognized auto group' unless group && group['type']=='fallback' && !group['proxies']
  group.merge!(check.reject{|k,v|%w[enable interval].include?(k)})
  group.merge!('use'=>['Google-Hot'],'empty-fallback'=>'REJECT')
  config
end

def render(config)
  groups=config.fetch('proxy-groups').to_h{|g|[g.fetch('name'),g]}
  names=config.fetch('proxies').map{|p|p.fetch('name')}
  raise 'unexpected topology' unless ['🚀 节点选择','♻️ 自动选择','🎯 直连模式','优先线路检测'].all? { |name| groups.key?(name) } &&
    !config['proxy-providers'] && groups['♻️ 自动选择']['proxies'].sort==names.sort
  raise 'direct node rule' if config.fetch('rules').any?{|r|names.include?(r.split(',').last)}
  health=lambda{|url,status,interval,timeout|
    {'enable'=>true,'url'=>url,'expected-status'=>status,'interval'=>interval,'lazy'=>false,'timeout'=>timeout}
  }
  general='https://cp.cloudflare.com/generate_204'
  providers={
    'Priority'=>health.call(general,'204',60,5000),
    'Merged'=>health.call(general,'204',1800,5000),
    'GPT-Hot'=>health.call('https://chatgpt.com/backend-api/codex/models','405',60,12000),
    'Video-Hot'=>health.call('https://www.youtube.com/robots.txt','200',60,9000)
  }
  config['proxy-providers']=providers.to_h{|n,h|
    [n,{'type'=>'file','path'=>"./proxy_provider/#{n}.yaml",'health-check'=>h}]
  }
  config['proxies']=[]
  groups.each do |n,g|
    next if n=='🎯 直连模式'
    g['proxies']-=names
    g.delete('proxies') if g['proxies'].empty?
    g['use']=n=='优先线路检测' ? ['Priority'] : ['Priority','Merged']
    if ['♻️ 自动选择','优先线路检测'].include?(n)
      g.delete('interval')
    end
  end
  {'OpenAI'=>'GPT-Hot','YouTube'=>'Video-Hot'}.each do |name,provider|
    hot=provider+' Auto'
    config['proxy-groups']<<{'name'=>hot,'type'=>'fallback','use'=>[provider],
      'empty-fallback'=>'REJECT','max-failed-times'=>2}.merge(providers.fetch(provider).reject{|k,v|%w[enable interval].include?(k)})
  end
  general_auto(config)
end

def index_for(all,rows)
  latest=rows.values.map{|r|r['last'].to_i/3600}.max || 0
  hour=[latest,Time.now.to_i/3600-2].max
  all.map do |p|
    r=rows[link(p)]
    h=recent(r,hour)
    [r&.fetch('ok',0)||0,r&.fetch('fail',0)||0,h,[p['name']].pack('m0')].join("\t")
  end.join("\n")+"\n"
end

def build(mode,path)
  if mode=='layout'
    cfg=read_conf(path)
    rendered=cfg.dig('proxy-providers','GPT-Hot') ? general_auto(cfg) : render(cfg)
    settings=LiveConfig.new(ARGV[2] || File.join(HOME,'profile-builder','config.yaml'))
    atomic(path,YAML.dump(settings.apply(rendered)))
    return
  end
  cfg=read_conf(TARGET)
  all=nodes(cfg)
  by=all.to_h{|n|[n.fetch('name'),n]}
  raise 'duplicate' unless by.size==all.size
  case mode
  when 'catalog'
    records=read_conf(LEDGER).to_h{|r|[r['node'],r]}
    puts index_for(all,records)
    pool=cfg.fetch('proxy-groups').find{|g|g['name']=='♻️ 自动选择'}.fetch('proxies')
    priority=cfg.fetch('proxy-groups').find{|g|g['name']=='优先线路检测'}.fetch('proxies')
    {'Priority'=>priority,'Merged'=>pool-priority}.each do |name,list|
      raise 'duplicate provider member' if list.uniq!=list
      store(File.join(path,name+'.yaml'),{'proxies'=>list.map{|n|by.fetch(n)}})
    end
    raise 'not a partition' unless pool.sort==by.keys.sort && (priority-pool).empty?
  when 'diversity'
    # Local labels are enough to compare server, network and transport diversity.
    servers={}
    networks={}
    YAML.safe_load(STDIN.read).fetch('names').each do |name|
      p=by.fetch(name)
      server=p.fetch('server').to_s.downcase
      net=case server
          when /\A(?:\d+\.){3}\d+\z/ then server.split('.')[0,3]
          when /:/ then server.split(':')[0,3]
          else server
          end
      puts [servers[server]||=servers.size,networks[net]||=networks.size,p.fetch('type')].join(' ')
    end
  when 'probe','shortlist'
    req=YAML.safe_load(STDIN.read)
    selected=req.fetch('names').map{|n|by.fetch(n)}
    raise 'empty probe selection' if mode=='probe' && selected.empty?
    if mode=='shortlist'
      # An empty pool is a legitimate fail-closed state after a cold start or retirement.
      store(path,{'proxies'=>selected})
    else
      ports=req.fetch('ports')
      listeners=selected.each_with_index.map{|p,i|
        {'name'=>"test#{i}",'type'=>'http','listen'=>'127.0.0.1','port'=>ports.fetch(i),'proxy'=>p.fetch('name')}
      }
      store(path,{'allow-lan'=>false,'listeners'=>listeners,'proxies'=>selected,
                  'mode'=>'rule','rules'=>['MATCH,REJECT'],'log-level'=>'silent'})
    end
  else
    raise 'unexpected mode'
  end
end
begin
  build(ARGV[0],ARGV[1]) if $PROGRAM_NAME==__FILE__
rescue StandardError => e
  warn "provider error #{e.class} at #{e.backtrace.first.split(':')[1]}"
  exit 1
end
