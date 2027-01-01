#!/usr/bin/python3
"""Health selection and file provider updates for the GPT-Merged OpenClash profile."""
import base64, collections, concurrent.futures, contextlib, fcntl, http.client, ipaddress
import json, os, random, re, socket, ssl, subprocess, sys, tempfile, time
from pathlib import Path
import probe
import urllib.parse
from runtime_settings import read_detection

HOME=Path(__file__).resolve().parent
ROOT=HOME.parent
PROFILE=ROOT/'config/GPT-Merged.yaml'
LIVE=ROOT/'GPT-Merged.yaml'
PROVIDERS=ROOT/'proxy_provider'
HOT={'OpenAI':'GPT-Hot','YouTube':'Video-Hot','Google':'Google-Hot'}
AUTO_PATH='/proxies/'+urllib.parse.quote('♻️ 自动选择',safe='')
MAIN_PATH='/proxies/'+urllib.parse.quote('🚀 节点选择',safe='')
BASE=('Priority','Merged')
VIDEO_AUTO='Video-Hot Auto'
VIDEO_STALL_MBPS=2
VIDEO_SWITCH_COOLDOWN=300
VIDEO_GOOGLE_MAX_AGE=3600
os.umask(0o077)

def write(path,data):
    if not isinstance(data,bytes):
        data=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
    probe.atomic(path,data)

def load(path):
    return json.loads(path.read_bytes()) if path.exists() else {}

def ruby(action,dest,**req):
    p=subprocess.run(['ruby','-E','UTF-8',str(HOME/'policy.rb'),action,str(dest)],
                     input=json.dumps(req,ensure_ascii=False).encode(),capture_output=True,timeout=80)
    if p.returncode:
        raise RuntimeError('policy '+action)
    return p.stdout

def controller():
    p=subprocess.run(['ruby','-ryaml','-e',
        "d=YAML.safe_load(File.read(ARGV[0]),aliases:true);puts d.fetch('external-controller').split(':').last;puts d.fetch('secret')",
        str(LIVE)],capture_output=True,timeout=25)
    if p.returncode:raise RuntimeError('read controller')
    port,secret=p.stdout.decode().splitlines()
    def request(path,method='GET',body=None):
        c=http.client.HTTPConnection('127.0.0.1',int(port),timeout=45)
        try:
            c.request(method,path, json.dumps(body,ensure_ascii=False).encode() if body else None,
                      {'Authorization':'Bearer '+secret,'Content-Type':'application/json'})
            response=c.getresponse()
            data=response.read()
            if response.status not in (200,204):
                raise RuntimeError('controller HTTP '+str(response.status))
            if data:return json.loads(data)
        finally:c.close()
    return request

def selected(api,service):
    if service=='Google':return api(AUTO_PATH)['now']
    parent=api('/proxies/'+service)
    name=parent['now']
    if name==HOT[service]+' Auto':
        name=api('/proxies/'+HOT[service]+'%20Auto')['now']
    elif name=='🚀 节点选择':
        data=api('/proxies')['proxies']
        while name in data and data[name].get('now'):name=data[name]['now']
    return name

def catalog(tmp):
    rows={}
    for line in ruby('catalog',tmp).decode().splitlines():
        passed,failed,w,encoded=line.split('\t')
        rows[base64.b64decode(encoded).decode()]=[int(passed),int(failed),w]
    if not rows:raise RuntimeError('empty catalog')
    return rows

def tier(row):
    ok,failed,w=row
    yes=w.count('S')
    n=yes+w.count('F')
    if n>=20 and yes*100>=95*n and w.endswith('SSS'):return 'stable'
    if n>=20 and yes*100>=70*n and w.endswith('S'):return 'standby'
    if n<20 and w.endswith('SS') and (not failed or w.endswith('SSS')):return 'provisional'
    return 'observe' if ok or not failed else 'pending'

@contextlib.contextmanager
def endpoints(names,tmp):
    ports=[]
    with contextlib.ExitStack() as stack:
        for _ in names:
            s=stack.enter_context(socket.socket())
            s.bind(('127.0.0.1',0))
            ports.append(s.getsockname()[1])
        cfg=tmp/'probe.yaml'
        ruby('probe',cfg,ports=ports,names=names)
    proc=subprocess.Popen([str(ROOT/'clash'),'-d',str(tmp),'-f',str(cfg)],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,group=65534)
    try:
        probe.ready(proc,ports)
        yield dict(zip(names,ports))
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()

def get(port,url,limit=262144,size=0,head=False):
    args=['/usr/bin/curl','-q','-s','--noproxy','','--proxy','http://127.0.0.1:'+str(port),
          '--http1.1','--suppress-connect-headers','-i','--connect-timeout','6',
          '--max-time','14' if size else '10','--max-filesize',str(limit),
          '--write-out','\n%{http_code} %{time_appconnect} %{time_starttransfer} %{time_total} %{size_download}']
    if head:args.append('--head')
    if size:args+=['--range','0-'+str(size-1),'-H','Accept-Encoding: br,gzip']
    else:args+=['--compressed']
    p=subprocess.run(args+[url],capture_output=True,timeout=18)
    if p.returncode:return None
    data,_,tail=p.stdout.rpartition(b'\n')
    code,tls,first,elapsed,count=tail.split()
    return int(code),float(tls),float(first),float(elapsed),int(count),data

def websocket(port):
    # Probe transport without account data. A 4xx handshake does not prove a broken tunnel.
    try:
        with contextlib.closing(http.client.HTTPSConnection('127.0.0.1',port,timeout=5,
                                              context=ssl.create_default_context())) as c:
            c.set_tunnel('ws.chatgpt.com',443)
            nonce=base64.b64encode(os.urandom(16)).decode()
            c.request('GET','/',headers={'Host':'ws.chatgpt.com','Upgrade':'websocket',
                'Connection':'Upgrade','Origin':'https://chatgpt.com','Sec-WebSocket-Version':'13',
                'Sec-WebSocket-Key':nonce})
            r=c.getresponse()
            if r.status!=101:return 'http-'+str(r.status)
            # RFC 6455 handshake verification.
            import hashlib
            expected=base64.b64encode(hashlib.sha1((nonce+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
            if r.getheader('Upgrade','').lower()!='websocket' or r.getheader('Sec-WebSocket-Accept')!=expected:
                return 'invalid'
            c.sock.settimeout(4)
            try:
                frame=c.sock.recv(2)
                return 'closed' if not frame or frame[0]&15==8 else 'open'
            except socket.timeout:return 'open'
    except (OSError,http.client.HTTPException,AttributeError):return 'unconfirmed'

def gpt(port):
    landing=get(port,'https://chatgpt.com/',2097152)
    if not landing or probe.classify(0,landing[-1])!='S':return None
    url='https://chatgpt.com/backend-api/codex/models'
    head=get(port,url,head=True)
    if not head or head[0]!=405:return None
    models=get(port,url)
    if not models or models[0]!=401:return None
    ws=websocket(port)
    trace=get(port,'https://chatgpt.com/cdn-cgi/trace')
    address=None
    if trace and trace[0]==200:
        ip=re.search(br'(?m)^ip=([a-fA-F0-9:.]+)\r?$',trace[-1])
        if ip:address=str(ipaddress.ip_address(ip[1].decode()))
    return dict(tls=round(max(landing[1],models[1]),3),first=round(models[2],3),ws=ws,ip=address)


def is_video_connection(row):
    domain=(row.get('metadata',{}).get('host') or '').lower().rstrip('.')
    chain=row.get('chains') or []
    return VIDEO_AUTO in chain and 'YouTube' in chain and (domain=='googlevideo.com' or domain.endswith('.googlevideo.com'))


def passive(api):
    # Only observe anonymous connection counters. Player buffers and reasons
    # for closed connections are not visible at the gateway.
    durations=[]
    def snapshot():
        video={}
        ws={}
        for row in api('/connections').get('connections') or []:
            domain=(row.get('metadata',{}).get('host') or '').lower()
            chain=row.get('chains') or []
            if is_video_connection(row):
                video[row['id']]=(chain[0],row.get('download',0))
            if 'OpenAI' in chain and domain=='ws.chatgpt.com':ws[row['id']]=row.get('start')
        return video,ws
    prev,ws=snapshot()
    samples=collections.defaultdict(list)
    ended=0
    start=time.monotonic()
    if ws or prev:
        for _ in range(4):
            time.sleep(2.5)
            now,live=snapshot()
            interval=time.monotonic()-start
            start=time.monotonic()
            totals=collections.Counter()
            for k,(name,size) in now.items():
                if k in prev and name==prev[k][0]:totals[name]+=max(0,size-prev[k][1])
            for name,size in totals.items():
                samples[name].append(round(8*size/interval/1e6,2))
            import datetime
            ended+=len(ws.keys()-live.keys())
            for key in ws.keys()-live.keys():
                if ws[key]:
                    try:durations.append(max(0,round(time.time()-datetime.datetime.fromisoformat(ws[key]).timestamp())))
                    except ValueError:pass
            prev,ws=now,live
    print('observed_video_windows',sum(map(len,samples.values())),'ws_ended_in_sample',ended)
    return samples,ended,durations

def video_sample(port,size,url):
    x=get(port,url,size,size)
    if not x or x[0]!=206 or x[4]!=size:return None
    headers=x[-1].partition(b'\r\n\r\n')[0].lower()
    if b'javascript' not in headers or b'content-range: bytes 0-' not in headers:return None
    return round(size*8/max(.001,x[3]-x[2])/1e6,2),round(x[2],3)

def google_home(reply):
    if not reply or reply[0]!=200:return False
    headers,_,body=reply[-1].lower().partition(b'\r\n\r\n')
    return bool(b'text/html' in headers and b'cf-mitigated: challenge' not in headers and
                b'<title>google</title>' in body and b'/search' in body and
                re.search(br'\bname\s*=\s*["\x27]?q\b',body) and
                not any(x in body for x in (b'/sorry/',b'recaptcha',b'unusual traffic')))

def google_check(port):
    # The same URL and HTTP method as the core's rapid failover check.
    url='https://www.google.com/'
    head=get(port,url,head=True)
    if not head or head[0]!=200:return None
    times=[]
    for i in range(2):
        if i:time.sleep(1)
        result=get(port,url,2097152)
        if not google_home(result):return None
        times.append(result[3])
    return max(times)

TARGET=10


def pool_path(service):
    if service=='Google':return AUTO_PATH
    return '/proxies/'+urllib.parse.quote(HOT[service]+' Auto',safe='')


def health(api,service):
    group=api(pool_path(service))
    pool=provider(api,HOT[service])
    if not pool and group.get('emptyFallback')=='REJECT' and group['all']==['REJECT']:
        # Mihomo reports the refusal sentinel as a member of an empty group.
        group=dict(group,all=[])
    if [p['name'] for p in pool]!=group['all']:
        raise RuntimeError(service+' provider changing')
    live=[]
    group['pending']=[]
    for p in pool:
        result=p.get('extra',{}).get(group['testUrl'],{})
        history=result.get('history') or []
        if not history:
            group['pending'].append(p['name'])
        elif result.get('alive') and history[-1].get('delay',0)>0:
            live.append(p['name'])
    return group,live


def eligible(row):
    return tier(row) in ('stable','standby','provisional')


def search(service,rows,hot,group,live,locations):
    previous=group['all']
    stats=hot[service].get('stats',{})
    valid={n for n in rows if service!='OpenAI' or eligible(rows[n])}
    def tested(n):return stats.get(n,{}).get('tested',0)
    cutoff=time.time()-300
    recent=[n for other in HOT if other!=service for n in hot.get(other,{}).get('chosen',[])]
    def passed(n):
        info=stats[n]
        if service=='Google':return info.get('seconds') is not None
        if service=='OpenAI':return 'tls' in info and not info.get('failed')
        return info.get('mbps',0)>0 and not info.get('failed')
    successful={n for n in stats if n in valid and passed(n)}
    strong=[n for n,row in rows.items() if eligible(row)]
    random.shuffle(strong)
    if service=='OpenAI':
        strong.sort(key=lambda n:({'stable':0,'standby':1,'provisional':2}[tier(rows[n])],tested(n)))
    else:
        strong.sort(key=tested)
    preferred=[n for n in dict.fromkeys(recent+sorted(successful,key=tested,reverse=True)+strong)
               if n in valid and n not in previous and (tested(n)<cutoff or n in successful)]
    active=[n for n in dict.fromkeys([group['now']]+previous) if n in live and n in valid]
    stale=[n for n in previous if n not in live and n in valid]
    count=len(active)
    budget=36 if count==0 else 24 if count==1 else 16 if count==2 else max(3,3*(TARGET-count))
    if service=='OpenAI' and 3<=count<TARGET:
        budget=max(8,budget)
    seen={locations[n][0] for n in stats if n in locations and tested(n)>=cutoff}
    servers={locations[n][0] for n in previous if n in locations}
    networks={locations[n][1] for n in previous if n in locations}
    outside=[]
    if service=='OpenAI':
        # Revisit a recovering node so it can complete three consecutive checks.
        recovering=[n for n in stats if n in valid and n not in previous and
                    stats[n].get('failed') and stats[n].get('recovered',0)>0]
        outside=sorted(recovering,key=tested)[:2]
        preferred=[n for n in preferred if n not in outside]
    def rank(n):
        server,network,_=locations[n]
        return server in servers,server in seen,network in networks
    while preferred and len(outside)<budget-1:
        n=min(preferred,key=rank)
        preferred.remove(n)
        outside.append(n)
        servers.add(locations[n][0]);networks.add(locations[n][1])
    rest=list(valid.difference(previous,preferred,outside))
    random.shuffle(rest)
    rest.sort(key=tested)
    rest.sort(key=rank)
    if rest:
        outside.insert(min(5,len(outside)),rest.pop(0))
        outside+=rest[:budget-len(outside)]
    elif preferred:
        # All eligible nodes are in the preferred set. Reuse the rotation slot.
        outside.append(min(preferred,key=rank))
    if not count:return outside[:8]+stale[:2]+outside[8:]+stale[2:]
    if service=='OpenAI' and count>=3:
        # Keep the incumbent first and test replacements before consuming the
        # whole wave on existing members. Recovery attempts still need three passes.
        return active[:1]+outside[:4]+active[1:]+outside[4:]+stale
    return active+outside+stale


def diverse(service,good,current,previous,locations):
    waiting=sorted(good,key=lambda n:(n!=current,n not in previous,
                           previous.index(n) if n in previous else 0,good[n])) if service=='Google' else sorted(good,key=good.get)
    chosen=[]
    servers,networks,types=set(),set(),set()
    while waiting and len(chosen)<TARGET:
        def score(n):
            server,network,kind=locations[n]
            return (n!=current,good[n][0] if service=='OpenAI' else 0,server in servers,network in networks,kind in types)
        n=min(waiting,key=score)
        chosen.append(n)
        waiting.remove(n)
        server,network,kind=locations[n]
        servers.add(server);networks.add(network);types.add(kind)
    return chosen


def commit(api,service,baseline,state,chosen,tmp,video_switch=None):
    # Stage outside the shared lock. Re-read other services' state at publication.
    stage=Path(tempfile.mkdtemp(dir=tmp))
    items=shortfiles(stage,{service:chosen}) if chosen!=baseline else {}
    with (HOME/'policy.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        hot=load(HOME/'hot.json')
        live,_=health(api,service)
        if live['all']!=baseline or hot[service]['chosen']!=baseline:
            raise RuntimeError(service+' membership changed during check')
        if video_switch:
            previous,_=video_switch
            if (live['now']!=previous['now'] or live.get('fixed')!=previous.get('fixed') or
                    api('/proxies/YouTube')['now']!=VIDEO_AUTO):
                raise RuntimeError('YouTube selection changed during the speed check')
        rows=load(HOME/'catalog.json')
        if not set(chosen)<=set(rows):raise RuntimeError('candidate retired during check')
        if items and service=='OpenAI' and not all(eligible(rows[n]) for n in chosen):
            raise RuntimeError('GPT classification changed')
        if items:
            replace_files(api,items)
        state['chosen']=chosen
        hot[service]=state
        write(HOME/'hot.json',hot)
        if video_switch:
            if activate_video_replacement(api,*video_switch):
                state['last_speed_switch']=int(time.time())
                write(HOME/'hot.json',hot)
            else:
                subprocess.run(['/usr/bin/logger','-t','gpt-routes','YouTube speed switch was not confirmed'])


def gpt_quality(row,info,result):
    if not result or result['ws'] in ('closed','invalid'):
        info.update(failed=True,recovered=0)
        return None
    if result['ip']:
        info['exit_changes']=info.get('exit_changes',0)+int(bool(info.get('ip')) and info['ip']!=result['ip'])
        info['ip']=result['ip']
    info.update({k:v for k,v in result.items() if k!='ip'})
    if info.get('failed'):
        info['recovered']=info.get('recovered',0)+1
        if info['recovered']<3:return None
        info['failed']=False
    if not eligible(row):return None
    return gpt_rank(row,info)


def gpt_rank(row,info):
    return ({'stable':0,'standby':1,'provisional':2}[tier(row)],info['ws']!='open',
            info.get('exit_changes',0),info['first'],info['tls'])


def video_quality(info):
    observed=info.get('cdn_mbps',0) if time.time()-info.get('sampled',0)<3600 else 0
    speed=max(info['mbps'],observed)
    info['target_mbps']=(0,10,20,35)[sum(speed>=v for v in (10,20,35))]
    return (-info['target_mbps'],-speed,info['ttfb'])


def video_observation(previous,rates,now):
    slow=len(rates)>=3 and min(rates)>0 and max(rates)<VIDEO_STALL_MBPS
    previous_minute=45<=now-previous.get('at',0)<=90
    count=min(2,1+(previous.get('slow_windows',0) if previous_minute else 0)) if slow else 0
    return {'rates':rates,'at':now,'slow_windows':count}


def video_stall_rate(state,observation,now):
    sampled=observation.get('at',0)
    if (observation.get('slow_windows',0)>=2 and 0<=now-sampled<90 and
            sampled>state.get('checked',0) and now-state.get('last_speed_switch',0)>=VIDEO_SWITCH_COOLDOWN):
        return max(observation['rates'])
    return None


def activate_video_replacement(api,previous,replacement):
    path=pool_path('YouTube')
    group,alive=health(api,'YouTube')
    if replacement not in alive:
        probe_path='/providers/proxies/Video-Hot/'+urllib.parse.quote(replacement,safe='')+'/healthcheck'
        query=urllib.parse.urlencode({'url':group['testUrl'],'timeout':9000,'expected':'200'})
        with contextlib.suppress(RuntimeError,OSError):
            api(probe_path+'?'+query)
        group,alive=health(api,'YouTube')
    if (replacement not in alive or group['all'][0]!=replacement or
            api('/proxies/YouTube')['now']!=VIDEO_AUTO or
            group.get('fixed') not in (previous.get('fixed'),'',None)):
        return False
    if group.get('fixed')==previous['now']:
        api(path,'DELETE')
    if api(path)['now']!=replacement:
        return False
    closed=0
    for row in api('/connections').get('connections') or []:
        if is_video_connection(row) and row['chains'][0]==previous['now']:
            with contextlib.suppress(RuntimeError,OSError):
                api('/connections/'+urllib.parse.quote(row['id'],safe=''),'DELETE')
                closed+=1
    subprocess.run(['/usr/bin/logger','-t','gpt-routes',f'YouTube switched after sustained low speed; video connections reconnected={closed}'])
    return True


def video_sample_url():
    # Read only the public sample field. The surrounding YAML can contain URL credentials.
    source = HOME / 'profile-builder/config.yaml'
    request = subprocess.run(
        ['ruby', '-ryaml', '-e',
         "d=YAML.safe_load_file(ARGV[0],aliases:false); puts d.fetch('video_sample_url',ARGV[1])",
         str(source), "https://www.youtube.com/s/_/ytmainappweb/_/js/k=ytmainappweb.base_module_set.en_US.jSY5G_Oqi4s.es5.O/am=AAAAAAAQAAAABEBq/d=1/exm=base/ed=1/br=1/rs=AGKMywENNra2bjHrHmkreNTy-MQzG7NDXA/m=late,app"],
        capture_output=True, text=True, check=True, timeout=10,
    )
    sample = urllib.parse.urlsplit(request.stdout.strip())
    if sample.scheme != 'https' or sample.hostname != 'www.youtube.com' or sample.username:
        raise RuntimeError('YouTube sample must be a public HTTPS URL at www.youtube.com')
    return sample.geturl()


def video_start(port,bundle):
    site=get(port,'https://www.youtube.com/robots.txt')
    if not site or site[0]!=200 or b'text/plain' not in site[-1].split(b'\r\n\r\n')[0]:return None
    return video_sample(port,192*1024,bundle)


def video_rotation(active,details,good,rotate=True):
    # Keep previously qualified healthy members while staggering the 1 MiB retests.
    now=time.time()
    known=[n for n in active if details.get(n,{}).get('mbps') and not details[n].get('failed')
           and 0<=now-details[n].get('google_checked',0)<VIDEO_GOOGLE_MAX_AGE]
    oldest=sorted(known,key=lambda n:details[n].get('tested',0))
    due=oldest[:2] if rotate and len(known)>=TARGET else []
    for n in known:
        if n not in due:good[n]=video_quality(details[n])
    return due
def refill(api,service,group,live,tmp,initial=False,slow_rate=None):
    rows=load(HOME/'catalog.json')
    hot=load(HOME/'hot.json')
    state=hot.setdefault(service,{'chosen':[]})
    baseline=group['all']
    if baseline!=state['chosen']:raise RuntimeError('pool membership changed')
    details=state.setdefault('stats',{})
    info=ruby('diversity',tmp,names=list(rows)).decode().splitlines()
    locations={n:tuple(v.split()) for n,v in zip(rows,info)}
    if len(locations)!=len(rows):raise RuntimeError('missing server information')
    names=search(service,rows,hot,group,live,locations)
    good={}
    current=group['now']
    if service=='OpenAI':
        for n in set(baseline)-set(live):
            v=details.setdefault(n,{})
            if not v.get('failed'):v.update(failed=True,recovered=0)
        live=[n for n in live if n in names]
        # Reuse a full successful check for at most five minutes, and only
        # for an existing member with a positive native check for this URL.
        for n in live:
            m=details.get(n,{})
            if (n not in group.get('pending',[]) and n in baseline and eligible(rows[n])
                    and 0<=time.time()-m.get('tested',0)<300 and not m.get('failed')
                    and 'tls' in m and 'first' in m and m.get('ws') not in (None,'invalid','closed')):
                good[n]=gpt_rank(rows[n],m)
        names=[n for n in names if n not in good]
    large=0
    faster={}
    if service=='YouTube':
        bundle=video_sample_url()
        traffic=load(HOME/'traffic.json').get('video',{})
        for n,v in traffic.items():
            rates=[r for r in v['rates'] if r>0]
            if time.time()-v['at']<90 and len(rates)>=2:
                details.setdefault(n,{}).update(cdn_mbps=min(rates),sampled=v['at'])
        due=video_rotation([n for n in live if n in rows],details,good,rotate=slow_rate is None)
        if slow_rate is None:
            names=due+[n for n in names if n not in good and n not in due]
        else:
            backups=sorted(set(live).intersection(rows)-{current},
                           key=lambda name:(video_quality(details[name]) if details.get(name,{}).get('mbps') else (0,0,0),name))
            names=backups+[n for n in names if n!=current and n not in backups]
    if initial and current in rows and (service!='OpenAI' or eligible(rows[current])):
        names=[current]+[n for n in names if n!=current]
    if not names and not good:raise RuntimeError('no eligible candidates for '+service)
    started=time.monotonic()
    initial_count=len(live)
    restored=False
    failed=set()
    tested=0
    goal=5 if initial_count<=2 else TARGET
    limit={'Google':3,'OpenAI':2,'YouTube':2}[service]
    def check(port):
        if service=='YouTube':return video_start(port,bundle)
        if service=='OpenAI':return gpt(port)
        return google_check(port)
    def enough():
        return (bool(faster) if slow_rate is not None else len(good)>=goal) or large>=3 or time.monotonic()-started>=100
    for start in range(0,len(names),12):
        if enough():break
        part=names[start:start+12]
        batch=Path(tempfile.mkdtemp(dir=tmp))
        with endpoints(part,batch) as ports, concurrent.futures.ThreadPoolExecutor(max_workers=limit) as workers:
            todo=iter(part)
            running={}
            def submit():
                n=next(todo,None)
                if n is not None:running[workers.submit(check,ports[n])]=n
            for _ in range(limit):submit()
            while running:
                done,_=concurrent.futures.wait(running,return_when=concurrent.futures.FIRST_COMPLETED)
                for future in done:
                    n=running.pop(future)
                    result=future.result()
                    if service=='YouTube' and result and large>=3:continue
                    tested+=1
                    item=details.setdefault(n,{})
                    item['tested']=int(time.time())
                    if service=='OpenAI':
                        score=gpt_quality(rows[n],item,result)
                    elif service=='YouTube':
                        score=None
                        good.pop(n,None)
                        if result:
                            large+=1
                            second=video_sample(ports[n],1024*1024,bundle)
                            if second and google_check(ports[n]) is not None:
                                measured=min(result[0],second[0])
                                item.update(mbps=measured,ttfb=max(result[1],second[1]),google_checked=int(time.time()))
                                score=video_quality(item)
                                if slow_rate is not None and measured>=max(slow_rate+0.5,1.25*slow_rate):
                                    faster[n]=(-measured,item['ttfb'])
                        item['failed']=score is None
                    else:
                        item['seconds']=result
                        score=result
                    if score is not None:good[n]=score
                    else:failed.add(n)
                    if good and not restored and failed.issuperset(live) and not initial:
                        current=next(iter(good))
                        state.update(passed=1,checked=int(time.time()),tested=tested,servers=1)
                        commit(api,service,baseline,state,[current],tmp)
                        baseline=[current]
                        restored=True
                        goal=5
                        subprocess.run(['/usr/bin/logger','-t','gpt-routes',service+' first verified route restored'])
                    if not enough():submit()
    video_switch=None
    if faster:
        current=min(faster,key=faster.get)
        video_switch=(group,current)
    elif slow_rate is not None:
        subprocess.run(['/usr/bin/logger','-t','gpt-routes',f'YouTube sustained low speed ({slow_rate:.2f} Mbps); no faster dual-verified route'])
    elif service=='YouTube' and slow_rate is None and current in good:
        speed=-good[current][1]
        fastest=max(-v[1] for v in good.values())
        busy=time.time()-traffic.get(current,{}).get('at',0)<90 and any(traffic[current]['rates'])
        if not busy and speed<35 and fastest>=1.25*speed and (speed<20 or fastest>=35):
            current=min(good,key=good.get)
    chosen=diverse(service,good,current,baseline,locations)
    state['stats']={n:v for n,v in details.items() if n in rows}
    state.update(checked=int(time.time()),healthy_before=initial_count,tested=tested,passed=len(good),
                 servers=len({locations[n][0] for n in chosen}))
    if service=='YouTube':state['large_samples']=large
    print(service,'tested',tested,'qualified',len(good),'selected',len(chosen),
          'servers',state['servers'],flush=True)
    if initial:
        if not chosen:raise RuntimeError('no validated candidates for '+service)
        replace_files(None,shortfiles(tmp,{service:chosen}))
        state['chosen']=chosen
        write(HOME/'hot.json',hot)
    else:
        commit(api,service,baseline,state,chosen or baseline,tmp,video_switch)
    if not chosen:raise RuntimeError('no passing routes; last provider retained')
    return len(chosen)


def pool_delay(count):
    if count==0:return 10
    if count==1:return 20
    if count==2:return 30
    return 60 if count<TARGET else 300


def task(service,watch):
    with (HOME/(service.lower()+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        api=None
        previous=None
        last_error=0
        while True:
            try:
                profile=subprocess.check_output(['uci','-q','get','openclash.config.config_path']).decode().strip()
                if profile!=str(PROFILE):
                    if not watch:raise RuntimeError('different active profile')
                    api=None
                    time.sleep(20)
                    continue
                if api is None:api=controller()
                group,live=health(api,service)
                state=load(HOME/'hot.json')[service]
                # Reload clears the native samples. Missing is not a failed HEAD.
                live=[] if state.get('passed')==0 else live+group['pending']
                count=len(live)
                elapsed=time.time()-state.get('checked',0)
                urgent=count<=2 and (previous is None or count<previous)
                delay=pool_delay(count)
                slow_rate=None
                if service=='YouTube' and group['now'] in live:
                    traffic=load(HOME/'traffic.json').get('video',{}).get(group['now'],{})
                    slow_rate=video_stall_rate(state,traffic,time.time())
                    if slow_rate is not None and api('/proxies/YouTube')['now']!=VIDEO_AUTO:
                        slow_rate=None
                if service=='OpenAI' and count==TARGET:
                    # Stagger the next full check by the age of the oldest member.
                    oldest=min(state['stats'].get(n,{}).get('tested',0) for n in group['all'])
                    delay=max(60,min(delay,oldest+300-state.get('checked',0)))
                if not watch or urgent or slow_rate is not None or elapsed>=delay or (group['pending'] and elapsed>=90):
                    with tempfile.TemporaryDirectory(prefix='oc-'+service.lower()+'-') as td:
                        count=refill(api,service,group,live,Path(td),slow_rate=slow_rate)
                previous=count
            except Exception as e:
                if not watch:raise
                api=None
                previous=0
                if time.monotonic()-last_error>=60 or not last_error:
                    reason=str(e) if type(e) is RuntimeError else type(e).__name__
                    subprocess.run(['/usr/bin/logger','-t','gpt-routes',service+' monitor: '+reason])
                    last_error=time.monotonic()
            if not watch:return
            time.sleep(10)


def newfile(name):
    return PROVIDERS/(name+'.yaml')

def provider(api,name):
    return api('/providers/proxies/'+name)['proxies']

def refresh_one(api,name,want):
    api('/providers/proxies/'+name,'PUT')
    for _ in range(10):
        if [p['name'] for p in provider(api,name)]==want:return
        time.sleep(.4)
    raise RuntimeError('unexpected provider membership '+name)

def replace_files(api,items,expect_total=None):
    before={}
    try:
        for name,(src,members) in items.items():
            dest=newfile(name)
            content=src.read_bytes()
            old=dest.read_bytes() if dest.exists() else None
            if content!=old:
                before[name]=old
                write(dest,content)
                if api:refresh_one(api,name,members)
            elif api and [v['name'] for v in provider(api,name)]!=members:
                refresh_one(api,name,members)
        if api and expect_total is not None:
            for _ in range(10):
                main=api(MAIN_PATH)['all']
                if sorted(n for n in main if n not in ('♻️ 自动选择','🎯 直连模式'))==sorted(expect_total):break
                time.sleep(.5)
            else:raise RuntimeError('manual pool membership')
        for service,name in HOT.items():
            if api and name in items:
                for _ in range(10):
                    if health(api,service)[0]['all']==items[name][1]:break
                    time.sleep(.5)
                else:raise RuntimeError(service+' auto membership')
    except Exception:
        for name,old in before.items():
            if old is not None:write(newfile(name),old)
        if api:
            for name in before:api('/providers/proxies/'+name,'PUT')
        raise
    print('providers written',','.join(before) or 'unchanged',flush=True)

def validate(path):
    if subprocess.run([str(ROOT/'clash'),'-t','-d',str(ROOT),'-f',str(path)],
                      capture_output=True,timeout=40).returncode:
        raise RuntimeError('Mihomo config check')

def shortfiles(tmp,lists):
    result={}
    for service,names in lists.items():
        name=HOT[service]
        path=tmp/(name+'.yaml')
        ruby('shortlist',path,names=names)
        validate(path)
        result[name]=(path,names)
    return result

def refresh(api,tmp):
    with (HOME/'writer.lock').open() as lock:
        fcntl.flock(lock,fcntl.LOCK_SH)
        rows=catalog(tmp)
        items={}
        for name in BASE:
            f=tmp/(name+'.yaml')
            validate(f)
            items[name]=(f,list_of(f))
        if sorted(items['Priority'][1]+items['Merged'][1])!=sorted(rows):
            raise RuntimeError('catalog not partitioned')
        state=load(HOME/'hot.json')
        if api:
            for service in HOT:
                kept=[n for n in state[service]['chosen'] if n in rows]
                if kept!=state[service]['chosen']:
                    state[service]['chosen']=kept
                    items.update(shortfiles(tmp,{service:kept}))
        replace_files(api,items,rows)
        write(HOME/'catalog.json',rows)
        if api:write(HOME/'hot.json',state)
        (HOME/'refresh-needed').unlink(missing_ok=True)
        print('catalog',len(rows),dict(collections.Counter(map(tier,rows.values()))))

def list_of(path):
    p=subprocess.run(['ruby','-ryaml','-E','UTF-8','-e',
      "YAML.safe_load(File.read(ARGV[0]),aliases:true).fetch('proxies').each{|n|puts [n['name']].pack('m0')}",str(path)],
      capture_output=True,timeout=25,check=True)
    return [base64.b64decode(v).decode() for v in p.stdout.splitlines()]

def run(action):
    global TARGET,VIDEO_STALL_MBPS,VIDEO_SWITCH_COOLDOWN
    detection=read_detection()
    TARGET=detection['hot_pool_size']
    VIDEO_STALL_MBPS=detection['video_stall_mbps']
    VIDEO_SWITCH_COOLDOWN=detection['video_switch_cooldown_seconds']
    if action in HOT or action.endswith('-watch'):
        service=action if action in HOT else {'google-watch':'Google','gpt-watch':'OpenAI','video-watch':'YouTube'}[action]
        task(service,action.endswith('-watch'))
        return
    if subprocess.check_output(['uci','-q','get','openclash.config.config_path']).decode().strip()!=str(PROFILE):
        raise RuntimeError('different active profile')
    api=controller()
    if action=='sample':
        observe(api)
        return
    if action not in ('init','refresh'):raise RuntimeError('unknown action')
    with (HOME/'policy.lock').open('a') as lock, tempfile.TemporaryDirectory(prefix='oc-tune-') as scratch:
        fcntl.flock(lock,fcntl.LOCK_EX)
        tmp=Path(scratch)
        refresh(None if action=='init' else api,tmp)
        if action=='init':
            for service in HOT:
                initial=selected(api,service)
                group={'all':[],'now':initial}
                sub=tmp/service
                sub.mkdir()
                refill(api,service,group,[initial],sub,True)


def observe(api):
    totals,ended,durations=passive(api)
    path=HOME/'traffic.json'
    data=load(path)
    now=int(time.time())
    video=data.get('video',{})
    for n,rates in totals.items():
        if any(rates):video[n]=video_observation(video.get(n,{}),rates,now)
    data['video']={n:v for n,v in video.items() if now-v['at']<3600}
    data['ws_ended_in_samples']=data.get('ws_ended_in_samples',0)+ended
    data['recent_ws_end_seconds']=(data.get('recent_ws_end_seconds',[])+durations)[-24:]
    data['sampled']=now
    write(path,data)

if __name__=='__main__':
    try:run(sys.argv[1])
    except Exception as e:
        import traceback
        msg='service selection '+sys.argv[1]+' '+type(e).__name__+' line '+str(traceback.extract_tb(e.__traceback__)[-1].lineno)
        if type(e) is RuntimeError:msg+=' '+str(e)
        print(msg,flush=True)
        subprocess.run(['/usr/bin/logger','-t','gpt-routes',msg])
        sys.exit(1)
