"""Runs inside a persistent, private filesystem/PID/network namespace. No credentials."""
import base64, hashlib, html, json, os, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request, uuid
from pathlib import Path
from html.parser import HTMLParser

jobs={}
PREVIEW_BYTES=6000

def preview(data,limit=PREVIEW_BYTES):
    if len(data)<=limit: return data.decode(errors='replace'),0
    omitted=len(data)-limit
    return (data[:limit//2].decode(errors='replace')+'\n[... '+str(omitted)+' bytes omitted; full output remains in the log ...]\n'+data[-(limit-limit//2):].decode(errors='replace')),omitted
class Text(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.links=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t in ('script','style'): self.skip+=1
        if t=='a':
            d=dict(a)
            if d.get('href'): self.links.append(d['href'])
    def handle_endtag(self,t):
        if t in ('script','style'): self.skip=max(0,self.skip-1)
    def handle_data(self,d):
        if not self.skip and d.strip(): self.parts.append(d.strip())

def allowed(path):
    p=Path(path).resolve()
    if not any(p.is_relative_to(Path(x)) for x in ('/workspace','/inputs','/home/agent','/tmp')): raise ValueError('Path outside the stage')
    return p

def poll(jid,seconds=0):
    job=jobs[jid]; p=job['p']; start=time.monotonic()
    while p.poll() is None and time.monotonic()-start<seconds:
        if time.monotonic()>job['deadline']:
            os.killpg(p.pid,signal.SIGKILL); p.wait(); job['timeout']=True; break
        if Path(job['path']).stat().st_size>job['offset']: break
        time.sleep(.1)
    if p.poll() is None and time.monotonic()>job['deadline']:
        os.killpg(p.pid,signal.SIGKILL); p.wait(); job['timeout']=True
    # Bound memory and model context even if a tool emits a huge log. Preserve the
    # full file; advance to this observation's end and return explicit head/tail.
    end=Path(job['path']).stat().st_size; size=end-job['offset']
    with open(job['path'],'rb') as f:
        f.seek(job['offset']); head=f.read(min(size,PREVIEW_BYTES))
        if size>PREVIEW_BYTES:
            f.seek(end-PREVIEW_BYTES//2); tail=f.read(PREVIEW_BYTES//2)
            output=head[:PREVIEW_BYTES//2].decode(errors='replace')+'\n[... '+str(size-PREVIEW_BYTES)+' bytes omitted; read full_log for details ...]\n'+tail.decode(errors='replace')
        else: output=head.decode(errors='replace')
    job['offset']=end
    return {'job_id':jid,'running':p.poll() is None,'exit_code':p.poll(),'timed_out':job.get('timeout',False),'output':output,'full_log':job['path'],'observed_bytes':size,'omitted_bytes':max(0,size-PREVIEW_BYTES),'more_output':Path(job['path']).stat().st_size>job['offset']}

def handle(name,a):
    if name=='shell':
        jid=uuid.uuid4().hex[:12]; path='/workspace/.tool-logs/'+jid+'.log'; Path(path).parent.mkdir(exist_ok=True)
        with open(path,'wb') as f: p=subprocess.Popen(['/bin/bash','--noprofile','--norc','-c',a['command']],cwd='/workspace',stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        seconds=max(1,int(a['timeout_seconds'])) if a.get('timeout_seconds') else None
        jobs[jid]={'p':p,'path':path,'offset':0,'deadline':time.monotonic()+seconds if seconds is not None else float('inf')}
        def expire():
            if p.poll() is None:
                jobs[jid]['timeout']=True
                try: os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError: pass
        if seconds is not None:
            timer=threading.Timer(seconds,expire);timer.daemon=True;timer.start()
        return poll(jid,min(300,max(0,float(a.get('yield_seconds',60)))))
    if name=='poll': return poll(a['job_id'],min(300,max(60,float(a.get('wait_seconds',60)))))
    if name=='view_image':
        p=allowed(a['path'])
        if p.stat().st_size>12*1024**2: raise ValueError('Image exceeds 12 MiB; resize it first')
        from PIL import Image
        import io
        im=Image.open(p).convert('RGB'); im.thumbnail((1600,1600)); out=io.BytesIO(); im.save(out,format='JPEG',quality=85)
        return {'mime':'image/jpeg','image':base64.b64encode(out.getvalue()).decode(),'path':str(p),'width':im.width,'height':im.height}
    if name=='web':
        if a['action']=='search': url='https://www.bing.com/search?format=rss&q='+urllib.parse.quote(a['query'])
        else: url=a['url']
        if not url.startswith(('https://','http://')): raise ValueError('Use a public HTTP(S) URL')
        req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 MechascentResearch/1.0'})
        with urllib.request.urlopen(req,timeout=30) as r: data=r.read(15*1024**2+1); mime=r.headers.get('Content-Type',''); final=r.url
        if len(data)>15*1024**2: raise ValueError('Download exceeds 15 MiB; use shell for larger files')
        h=hashlib.sha256(data).hexdigest(); d=Path('/workspace/references'); d.mkdir(exist_ok=True)
        ext='.pdf' if 'pdf' in mime else '.html' if 'html' in mime else '.txt'
        p=d/(h[:16]+ext); p.write_bytes(data)
        meta={'url':url,'final_url':final,'retrieved_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'sha256':h,'path':str(p),'mime':mime}
        (d/(h[:16]+'.json')).write_text(json.dumps(meta,indent=2))
        if 'pdf' in mime: return meta|{'note':'PDF saved. Use pdftotext or render pages to inspect.'}
        parser=Text(); parser.feed(data.decode('utf-8',errors='replace'))
        plain='\n'.join(parser.parts); text_path=d/(h[:16]+'.parsed.txt');text_path.write_text(plain)
        excerpt,omitted=preview(plain.encode())
        return meta|{'text':excerpt,'text_path':str(text_path),'omitted_bytes':omitted,'links':[urllib.parse.urljoin(final,x) for x in parser.links[:24]]}
    if name=='validate_step':
        p=allowed(a['path'])
        code='import FreeCAD,Part,json,sys; s=Part.Shape();s.read(sys.argv[1]);print(json.dumps({"solids":len(s.Solids),"null":s.isNull()}))'
        env=dict(os.environ,PYTHONPATH='/opt/mechasent-runtime/usr/lib')
        r=subprocess.run(['/opt/mechasent-runtime/AppRun','python','-c',code,str(p)],env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=90)
        if r.returncode: return {'error':'STEP cannot be imported: '+r.stderr[-1500:]}
        result=json.loads(r.stdout.strip().splitlines()[-1])
        if result['null'] or result['solids']<1: return {'error':'STEP must contain at least one solid'}
        return result
    if name=='stop_jobs':
        for j in jobs.values():
            if j['p'].poll() is None:
                os.killpg(j['p'].pid,signal.SIGKILL); j['p'].wait()
        return {'stopped':True}
    if name=='ping': return {'ok':True,'pid':os.getpid()}
    raise ValueError('Unknown tool')

if __name__=='__main__':
    for line in sys.stdin:
        try:
            req=json.loads(line); out=handle(req['name'],req.get('arguments',{})); print(json.dumps({'ok':True,'result':out}),flush=True)
        except Exception as e: print(json.dumps({'ok':False,'error':str(e)}),flush=True)

