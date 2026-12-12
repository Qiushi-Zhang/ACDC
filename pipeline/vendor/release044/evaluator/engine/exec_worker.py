"""Sequential fresh-interpreter worker. Pure IPC; native libraries initialize after exec.

Native libraries initialize only in the fresh child. No submitted Python or model-selected module.
"""
import ctypes,hashlib,importlib,json,os,selectors,signal,subprocess,sys,time,uuid
from pathlib import Path

class LocalTimeout(TimeoutError):pass
class IntegrityFailure(RuntimeError):pass
PROTECTED={'IntegrityFailure','AccountingFault','SpendLimit','Cancelled','KeyboardInterrupt','SystemExit'}
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,obj):
 path=Path(path);temp=path.with_name(path.name+'.tmp');temp.write_text(json.dumps(obj,allow_nan=False));temp.replace(path)
def checked(path,expected,root):
 p=Path(path).resolve()
 if not p.is_relative_to(root) or digest(p)!=expected:raise IntegrityFailure('INTEGRITY_HALT worker message binding')
 return json.loads(p.read_text())

class Worker:
 def __init__(self,module,factory,initial,output,python=None):
  self.module=module;self.factory=factory;self.initial=initial;self.output=Path(output).resolve();self.output.mkdir(parents=True,exist_ok=False)
  self.python=python or sys.executable;self.process=None;self.log=None;self.counter=0
 def start(self):
  init=self.output/'init.json'
  if not init.exists():write(init,dict(module=self.module,factory=self.factory,initial=self.initial))
  self.log=(self.output/'worker.log').open('ab')
  self.process=subprocess.Popen([self.python,'-B',str(Path(__file__).resolve()),'--child',str(init),digest(init),str(os.getpid())],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,start_new_session=True,bufsize=0)
 def close(self):
  if self.process is not None:
   if self.process.poll() is None:
    try:os.killpg(self.process.pid,signal.SIGKILL)
    except ProcessLookupError:pass
   self.process.wait();self.process.stdin.close();self.process.stdout.close();self.process=None
  if self.log is not None:self.log.close();self.log=None
 def call(self,args,seconds):
  if seconds<=0:raise LocalTimeout('Local CAD budget exhausted before query')
  deadline=time.monotonic()+seconds;self.counter+=1;request=self.output/('request_'+str(self.counter)+'.json');write(request,args)
  try:
   if self.process is None:self.start()
   message=(json.dumps(dict(path=str(request),sha256=digest(request)))+'\n').encode()
   if len(message)>4096:raise ValueError('Oversized worker control message')
   self.process.stdin.write(message);buffer=b''
   with selectors.DefaultSelector() as selector:
    selector.register(self.process.stdout,selectors.EVENT_READ)
    while b'\n' not in buffer:
     remaining=deadline-time.monotonic()
     if remaining<=0 or not selector.select(remaining):raise LocalTimeout('Local CAD query deadline exceeded after %.3fs'%seconds)
     block=os.read(self.process.stdout.fileno(),4096)
     if not block:raise RuntimeError('Fresh CAD worker exited before result')
     buffer+=block
     if len(buffer)>4096:raise RuntimeError('Invalid worker control response')
   notice=json.loads(buffer)
   if notice.get('status')=='protected':raise IntegrityFailure('INTEGRITY_HALT '+notice['error_type']+': '+notice['reason'])
   if notice.get('status')=='error':raise RuntimeError(notice['error_type']+': '+notice['reason'])
   response=checked(notice['path'],notice['sha256'],self.output)
   if response['status']=='protected':raise IntegrityFailure('INTEGRITY_HALT '+response['error_type']+': '+response['reason'])
   if response['status']=='error':raise RuntimeError(response['error_type']+': '+response['reason'])
   if response['status']!='ok':raise RuntimeError('Unknown worker response')
   return response['result']
  except BaseException:self.close();raise
 def __enter__(self):return self
 def __exit__(self,*args):self.close()

def child(init,expected,parent):
 # Close with the owning CAD process even if an outer deadline kills it.
 if ctypes.CDLL(None).prctl(1,signal.SIGKILL,0,0,0)!=0:os._exit(71)
 if os.getppid()!=parent:os._exit(72)
 root=Path(init).resolve().parent
 channel=os.fdopen(os.dup(1),'w',buffering=1);os.dup2(2,1)
 # Preserve a clean control channel despite native-library informational output.
 def error(exc):return dict(status='protected' if type(exc).__name__ in PROTECTED or str(exc).startswith('INTEGRITY_HALT') else 'error',error_type=type(exc).__name__,reason=str(exc))
 initial_error=None
 try:
  config=checked(init,expected,root);factory=getattr(importlib.import_module(config['module']),config['factory']);fn=factory(config['initial'])
 except BaseException as exc:initial_error=error(exc)
 for line in sys.stdin:
  if initial_error is not None:
   channel.write(json.dumps(initial_error)+'\n');return
  try:
   message=json.loads(line);request=Path(message['path']).resolve();args=checked(request,message['sha256'],root)
   try:response=dict(status='ok',result=fn(*args))
   except BaseException as exc:response=error(exc)
   target=request.with_name(request.stem+'_response.json');write(target,response);channel.write(json.dumps(dict(path=str(target),sha256=digest(target)))+'\n')
  except BaseException as exc:channel.write(json.dumps(error(exc))+'\n');return
if __name__=='__main__':
 if len(sys.argv)!=5 or sys.argv[1]!='--child':raise SystemExit('Worker child entry only')
 child(sys.argv[2],sys.argv[3],int(sys.argv[4]))
