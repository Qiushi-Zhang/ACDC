"""Fresh credential-free Chrome renderer over private CDP pipes; no user profile.

Public requests are intercepted before dispatch. All children are bounded by a
hard deadline and reaped as a process group. Browser error pages are not sources.
"""
import base64,json,os,select,signal,socket,ipaddress,subprocess,sys,tempfile,time
from datetime import datetime,timezone
from urllib.parse import urlsplit
from .source_retrieval import public_url,RetrievalUnavailable,MAX_BYTES

class Pipe:
    def __init__(self,profile):
        cr,cw=os.pipe();rr,rw=os.pipe()
        # A small exec wrapper maps inherited descriptors AFTER subprocess closes others.
        wrapper='import os,sys; a,b=int(sys.argv[1]),int(sys.argv[2]); x=os.dup(a);y=os.dup(b);os.dup2(x,3);os.dup2(y,4);os.set_inheritable(3,True);os.set_inheritable(4,True);os.execv(sys.argv[3],sys.argv[3:])'
        browser='/opt/google/chrome/chrome'
        self.p=subprocess.Popen([sys.executable,'-c',wrapper,str(cr),str(rw),browser,'--headless','--disable-gpu','--no-first-run','--disable-background-networking','--disable-extensions','--disable-dev-shm-usage','--remote-debugging-pipe','--user-data-dir='+profile,'about:blank'],pass_fds=(cr,rw),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        os.close(cr);os.close(rw);self.write=cw;self.read=rr;self.seq=0;self.buf=b'';self.session=None;self.responses={};self.events=[]
    def send(self,method,params=None,session=True):
        self.seq+=1;m=dict(id=self.seq,method=method,params=params or {})
        if session and self.session:m['sessionId']=self.session
        os.write(self.write,json.dumps(m).encode()+b'\0');return self.seq
    def pump(self,end):
        if time.monotonic()>=end:raise RetrievalUnavailable('Rendered source deadline')
        if not select.select([self.read],[],[],min(.25,end-time.monotonic()))[0]:return
        chunk=os.read(self.read,65536)
        if not chunk:raise RetrievalUnavailable('Renderer exited before source capture')
        self.buf+=chunk
        if len(self.buf)>MAX_BYTES*3:raise ValueError('Browser response exceeds bounded size')
        while b'\0' in self.buf:
            raw,self.buf=self.buf.split(b'\0',1);m=json.loads(raw)
            if 'id' in m:self.responses[m['id']]=m;continue
            if m.get('method')=='Fetch.requestPaused':
                p=m['params'];url=p['request']['url']
                try:
                    host=public_url(url).hostname
                    # Resolve before allowing browser network; no private/local origins.
                    ips={r[4][0] for r in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)}
                    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):raise ValueError('Nonpublic browser origin')
                    self.send('Fetch.continueRequest',dict(requestId=p['requestId']))
                except (ValueError,OSError):self.send('Fetch.failRequest',dict(requestId=p['requestId'],errorReason='BlockedByClient'))
            elif m.get('method')=='Network.responseReceived':self.events.append(m['params'])
    def call(self,method,params,end,session=True):
        ident=self.send(method,params,session)
        while ident not in self.responses:self.pump(end)
        result=self.responses.pop(ident)
        if 'error' in result:raise RuntimeError('Browser protocol error: '+str(result['error']))
        return result.get('result',{})
    def close(self):
        try:os.killpg(self.p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        self.p.wait(timeout=5);os.close(self.read);os.close(self.write)

def fetch_rendered(url,sku,deadline):
    public_url(url)
    if not sku:raise ValueError('Exact stock identifier required')
    end=min(deadline,time.monotonic()+35)
    with tempfile.TemporaryDirectory(prefix='mechascent-public-render-',ignore_cleanup_errors=True) as profile:
        c=Pipe(profile)
        try:
            target=c.call('Target.createTarget',{'url':'about:blank'},end,False)['targetId']
            c.session=c.call('Target.attachToTarget',dict(targetId=target,flatten=True),end,False)['sessionId']
            for method in ('Page.enable','Runtime.enable','Network.enable'):c.call(method,{},end)
            c.call('Fetch.enable',dict(patterns=[{'urlPattern':'*','requestStage':'Request'}]),end)
            c.call('Page.navigate',{'url':url},end)
            last=None;stable=0
            while time.monotonic()<end:
                value=c.call('Runtime.evaluate',dict(expression='JSON.stringify({url:location.href,text:document.body?document.body.innerText:"",html:document.documentElement.outerHTML})',returnByValue=True),end)
                raw=value.get('result',{}).get('value')
                if raw:
                    doc=json.loads(raw)
                    if sku in doc['text']:
                        stable=stable+1 if doc['text']==last else 0;last=doc['text']
                        if stable>=2:
                            public_url(doc['url'])
                            if urlsplit(doc['url']).hostname!=urlsplit(url).hostname:raise ValueError('Rendered source changed supplier origin')
                            responses=[x['response'] for x in c.events if x.get('type')=='Document' and x['response']['url']==doc['url']]
                            if not responses or responses[-1]['status']!=200:raise RetrievalUnavailable('No successful supplier document response')
                            body=doc['html'].encode()
                            if len(body)>MAX_BYTES:raise ValueError('Rendered DOM exceeds source byte cap')
                            return dict(source_url=url,final_url=doc['url'],redirects=[],http_status=200,content_type='text/html; charset=utf-8',body_base64=base64.b64encode(body).decode(),fetched_at=datetime.now(timezone.utc).isoformat(),transport='Isolated public browser rendered DOM; no saved profile/auth',representation='rendered_dom')
                until=min(end,time.monotonic()+.4)
                while time.monotonic()<until:c.pump(until+.01)
            raise RetrievalUnavailable('Rendered page did not expose requested stock identity within bound')
        finally:c.close()


from .source_retrieval import Collector
class RenderedCollector(Collector):
    def acquire(self,request,fields,deadline):
        # Cache lives separately from static-only collectors; no failed static
        # receipt is rewritten. Other suppliers retain ordinary HTTPS retrieval.
        from .mcmaster_product import stock
        if stock(request['source_url']) is None:return super().acquire(request,fields,deadline)
        self.fetcher=lambda url,end:fetch_bounded(url,request['sku'],end)
        try:return super().acquire(request,fields,deadline)
        finally:
            from .source_retrieval import fetch
            self.fetcher=fetch


def fetch_bounded(url,sku,deadline):
    """Credential-free helper enforces DNS/browser lifetime outside the runner."""
    remaining=min(40.,deadline-time.monotonic())
    if remaining<=0:raise RetrievalUnavailable('Renderer deadline before dispatch')
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    p=subprocess.run([sys.executable,'-m','supervisor.source_browser','--worker'],input=json.dumps(dict(url=url,sku=sku,seconds=remaining)),text=True,capture_output=True,cwd=root,env={'PATH':'/usr/bin:/bin','PYTHONPATH':str(root)},timeout=remaining+7)
    if p.returncode:
        error=json.loads(p.stdout) if p.stdout else dict(type='RuntimeError',reason='Renderer worker failed')
        if error['type']=='RetrievalUnavailable':raise RetrievalUnavailable(error['reason'])
        raise RuntimeError('Rendered source implementation failure: '+error['reason'])
    return json.loads(p.stdout)

if __name__=='__main__':
    if sys.argv[1:]!=['--worker']:raise SystemExit('Renderer worker only')
    control=json.loads(sys.stdin.read())
    def expired(*args):raise RetrievalUnavailable('Hard renderer deadline')
    signal.signal(signal.SIGALRM,expired);signal.setitimer(signal.ITIMER_REAL,control['seconds'])
    try:
        result=fetch_rendered(control['url'],control['sku'],time.monotonic()+control['seconds']);signal.setitimer(signal.ITIMER_REAL,0);print(json.dumps(result))
    except Exception as exc:
        signal.setitimer(signal.ITIMER_REAL,0);print(json.dumps(dict(type=type(exc).__name__,reason=str(exc))));raise SystemExit(1)
