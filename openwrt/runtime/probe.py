#!/usr/bin/python3
"""Hourly anonymous ChatGPT checks on one immutable OpenClash profile."""
import concurrent.futures
import fcntl
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time
from runtime_settings import read_detection

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
CORE=ROOT/'clash'
PROFILE=ROOT/'config/GPT-Merged.yaml'
BATCH=None
WORKERS=None
os.umask(0o077)

def atomic(p,data):
    tmp=p.with_suffix(p.suffix+'.tmp')
    with tmp.open('wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,p)

def log(message):
    print(message,flush=True)
    subprocess.run(['/usr/bin/logger','-t','gpt-week',message],check=False)

def yaml(action,*args):
    out=subprocess.run(['/usr/bin/ruby','-E','UTF-8',str(HERE/'profile.rb'),action,*map(str,args)],
                       stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=210)
    if out.returncode:
        raise RuntimeError('profile-'+action)
    return out.stdout.decode().strip()

def classify(code,reply):
    # A valid response must come from a verified TLS session for chatgpt.com.
    if not reply and code in (28,35,52,55,56,60,97):
        return 'F'
    if code!=0:
        return '?'
    headers,_,body=reply.partition(b'\r\n\r\n')
    if not re.match(br'HTTP/\S+ 200(?: |\r)',headers) or b'text/html' not in headers.lower():
        return '?'
    body=body[:131072].lower()
    if b'cf-mitigated: challenge' in headers.lower() or b'just a moment' in body[:2048]:
        return '?'
    return 'S' if re.search(br'<title[^>]*>\s*chatgpt(?:\s|<|[-|:])',body) else '?'

def check(port):
    c=subprocess.run(['/usr/bin/curl','-q','-s','--proxy','http://127.0.0.1:'+str(port),
        '--noproxy','','--compressed','--http1.1','--suppress-connect-headers','-i','--connect-timeout','8',
        '--max-time','10','--max-filesize','2097152','https://chatgpt.com/'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=15)
    return classify(c.returncode,c.stdout),c.returncode

def prepare(src,tmp):
    sockets=[]
    try:
        for _ in range(BATCH):
            s=socket.socket()
            sockets.append(s)
            s.bind(('127.0.0.1',0))
        ports=[s.getsockname()[1] for s in sockets]
        rows=yaml('prepare',src,tmp,','.join(map(str,ports)))
        batches=[list(map(int,r.split(','))) for r in rows.splitlines()]
        ids=[i for batch in batches for i in batch]
        if not ids or sorted(ids)!=list(range(len(ids))):
            raise RuntimeError('bad-ids')
        return batches,ports
    finally:
        for s in sockets:s.close()

def ready(proc,ports):
    wanted={'0100007F:%04X'%p for p in ports}
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError('core-start')
        active={r.split()[1]:r.split()[9] for r in Path('/proc/net/tcp').read_text().splitlines()[1:]
                if r.split()[3]=='0A' and r.split()[1] in wanted}
        if len(active)==len(wanted):
            links=set()
            for fd in Path('/proc',str(proc.pid),'fd').iterdir():
                try:links.add(os.readlink(fd))
                except FileNotFoundError:pass
            if all('socket:['+i+']' in links for i in active.values()):
                return
        time.sleep(.1)
    raise RuntimeError('listener-start')

class BatchUnavailable(RuntimeError):
    pass


def batch(tmp,b,ports):
    # The service GID bypasses transparent interception for the probe's own egress.
    boot_log=tmp/'boot.log'
    with boot_log.open('wb') as output:
        proc=subprocess.Popen([str(CORE),'-d',str(tmp),'-f',str(tmp/(str(b)+'.yaml'))],
            group=65534,stdout=output,stderr=output)
        try:
            try:
                ready(proc,ports)
            except RuntimeError as exc:
                hint=boot_log.read_text(errors='replace')[-4096:].lower()
                category='port-conflict' if 'address already in use' in hint else str(exc)
                raise BatchUnavailable(category) from exc
            with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
                outcome=list(ex.map(check,ports))
            if proc.poll() is not None:
                raise BatchUnavailable('core-exit')
            return outcome
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

def report(started,results,completed,phase):
    summary=dict(started=started,updated=int(time.time()),phase=phase,total=len(results),tested=completed,
                 success=results.count('S'),failed=results.count('F'),inconclusive=completed-results.count('S')-results.count('F'))
    atomic(HERE/'status.json',json.dumps(summary).encode()+b'\n')

def hourly():
    global BATCH, WORKERS
    options=read_detection()
    BATCH=options['batch_size']
    WORKERS=options['workers']
    with (HERE/'probe.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        pending=HERE/'pending'
        # Keep the exact snapshot and results until they have been committed.
        pending.mkdir(exist_ok=True)
        saved=pending/'result'
        snapshot=pending/'input.yaml'
        if saved.exists():
            log(yaml('record',saved).replace('\n',' '))
            previous=int(saved.read_text().split()[0])
            saved.unlink()
            if previous//3600==int(time.time())//3600:
                return
        started=int(time.time())
        status=HERE/'status.json'
        if status.is_file():
            prev=json.loads(status.read_bytes())
            if prev['started']//3600==started//3600 and prev['phase']=='complete':
                return
        atomic(snapshot,PROFILE.read_bytes())
        with tempfile.TemporaryDirectory(prefix='gpt-hour-',dir='/tmp') as td:
            tmp=Path(td)
            batches,ports=prepare(snapshot,tmp)
            results=['?']*sum(len(x) for x in batches)
            completed=0
            report(started,results,completed,'testing')
            for b,indices in enumerate(batches):
                if time.time()-started>3420:
                    break
                try:
                    outcome=batch(tmp,b,ports[:len(indices)])
                except BatchUnavailable as exc:
                    log(f'hourly batch {b+1} unavailable ({exc}); {len(indices)} unknown')
                    continue
                for i,(flag,_) in zip(indices,outcome):
                    results[i]=flag
                completed+=len(indices)
                atomic(saved,(str(started)+' '+str(int(time.time()))+' '+''.join(results)+'\n').encode())
                report(started,results,completed,'testing')
        end=int(time.time())
        atomic(saved,(str(started)+' '+str(end)+' '+''.join(results)+'\n').encode())
        msg=yaml('record',saved)
        report(started,results,completed,'complete' if completed==len(results) else 'partial')
        log(msg.replace('\n',' '))
        saved.unlink()

if __name__=='__main__':
    try:
        hourly()
    except Exception as exc:
        import traceback
        cause=exc.args[0] if type(exc) is RuntimeError else type(exc).__name__
        log('hourly failed: %s at %s'%(cause,traceback.extract_tb(exc.__traceback__)[-1].lineno))
        raise SystemExit(1)
