import fcntl, json, os, selectors, signal, subprocess, time
from pathlib import Path
from .common import ROOT, BudgetStop, Cancelled

def runtime_settings():
    if SETTINGS is None: raise RuntimeError('Explicit runtime configuration required')
    return dict(SETTINGS)

SETTINGS = None

class Sandbox:
    def __init__(self,stage,deadline,cancel,memory_gib=6,tick=lambda:None,network=True):
        self.tick=tick; self.network=network
        self.stage=Path(stage); self.deadline=deadline; self.cancel=cancel; self.proc=None; self.net=None; self.memory_gib=memory_gib
        for d in ('inputs','workspace','home','tmp','network'): (self.stage/d).mkdir(parents=True,exist_ok=True)
        # Make ordinary `python` and `python3` use the same supplied CadQuery runtime.
        # The FreeCAD bundle's interpreter remains explicitly accessible via AppRun.
        bindir=self.stage/'home/.local/bin'; bindir.mkdir(parents=True,exist_ok=True)
        alias=bindir/'python'
        if not alias.exists() and not alias.is_symlink(): alias.symlink_to('/usr/bin/python3')
        (self.stage/'network/resolv.conf').write_text('nameserver 10.0.2.3\n')
    def start(self):
        conf=runtime_settings(); rd,wr=os.pipe()
        cmd=['bwrap','--unshare-all','--die-with-parent','--new-session','--clearenv','--info-fd',str(wr)]
        for p in ('/usr','/bin','/lib','/lib64','/etc/ssl','/etc/fonts','/etc/passwd','/etc/group'):
            if Path(p).exists(): cmd+=['--ro-bind',p,p]
        if Path('/opt/google/chrome').exists(): cmd+=['--ro-bind','/opt/google/chrome','/opt/google/chrome']
        cmd+=['--proc','/proc','--dev','/dev','--tmpfs','/run',
              '--ro-bind',str(self.stage/'inputs'),'/inputs','--bind',str(self.stage/'workspace'),'/workspace',
              '--bind',str(self.stage/'home'),'/home/agent','--bind',str(self.stage/'tmp'),'/tmp',
              '--ro-bind',str(self.stage/'network/resolv.conf'),'/etc/resolv.conf',
              '--ro-bind',conf['freecad'],'/opt/mechasent-runtime',
              '--ro-bind',conf['cadlibs'],'/opt/cadlibs',
              '--ro-bind',str(Path(__file__).with_name('worker.py')),'/runner/worker.py',
              '--ro-bind',str(ROOT/('checks' if self.network else 'design_checks')),'/checks',
              '--setenv','HOME','/home/agent','--setenv','PATH','/home/agent/.local/bin:/usr/bin:/bin:/opt/mechasent-runtime/usr/bin',
              '--setenv','PYTHONPATH','/home/agent/.local/lib/python3.12/site-packages:/opt/cadlibs',
              '--setenv','LANG','C.UTF-8','--setenv','XDG_CONFIG_HOME','/home/agent/.config',
              '--setenv','XDG_CACHE_HOME','/home/agent/.cache','--setenv','OMP_NUM_THREADS','1',
              '--setenv','OPENBLAS_NUM_THREADS','1','--setenv','PIP_BREAK_SYSTEM_PACKAGES','1',
              '--chdir','/workspace','/usr/bin/python3','-u','/runner/worker.py']
        env=dict(os.environ); userrun='/run/user/'+str(os.getuid())
        env.update(XDG_RUNTIME_DIR=userrun,DBUS_SESSION_BUS_ADDRESS='unix:path='+userrun+'/bus')
        limits=[] if self.memory_gib is None else ['-p',f'MemoryMax={self.memory_gib}G','-p','MemorySwapMax=0']
        cmd=['systemd-run','--user','--scope','--quiet','--collect','-p','OOMPolicy=continue',*limits,*cmd]
        log=open(self.stage/'sandbox.log','ab')
        self.proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,pass_fds=(wr,),env=env,start_new_session=True,text=True,bufsize=1)
        log.close(); os.close(wr)
        sel=selectors.DefaultSelector(); sel.register(rd,selectors.EVENT_READ)
        info=b''; end=time.monotonic()+12
        try:
            while time.monotonic()<end:
                if sel.select(.2):
                    b=os.read(rd,4096)
                    if not b: break
                    info+=b
                    try: data=json.loads(info); break
                    except ValueError: pass
            else: raise RuntimeError('Sandbox startup timed out')
            if not info: raise RuntimeError('Sandbox unavailable: '+(self.stage/'sandbox.log').read_text()[-1600:])
            data=json.loads(info)
        finally: sel.close(); os.close(rd)
        # info-fd can arrive before the child finishes namespace setup. Wait for
        # its worker before slirp attempts setns; no networking is needed to ping.
        self.call('ping',{})
        if not self.network:
            return self
        env=dict(os.environ,LD_LIBRARY_PATH=str(ROOT/'.tools/net/usr/lib/x86_64-linux-gnu'))
        ready_r,ready_w=os.pipe()
        # Bubblewrap can enter a nested user namespace after creating the network
        # namespace. slirp must join the network namespace's owner, not whichever
        # user namespace the worker happens to occupy at the moment it starts.
        netfd=os.open(f"/proc/{data['child-pid']}/ns/net",os.O_RDONLY)
        try: ownerfd=fcntl.ioctl(netfd,0xb701)  # Linux NS_GET_USERNS
        finally: os.close(netfd)
        try:
            with open(self.stage/'network.log','wb') as log:
                self.net=subprocess.Popen([str(ROOT/'.tools/net/usr/bin/slirp4netns'),'--configure','--disable-host-loopback','--userns-path',f'/proc/self/fd/{ownerfd}','--ready-fd',str(ready_w),str(data['child-pid']),'tap0'],env=env,pass_fds=(ready_w,ownerfd),stdout=subprocess.DEVNULL,stderr=log)
        finally: os.close(ownerfd)
        os.close(ready_w); s=selectors.DefaultSelector(); s.register(ready_r,selectors.EVENT_READ)
        try:
            if not s.select(12) or os.read(ready_r,1)!=b'1': raise RuntimeError('Private internet namespace failed: '+(self.stage/'network.log').read_text()[-800:])
        finally: s.close(); os.close(ready_r)
        self.call('ping',{})
        return self
    def call(self,name,args):
        if self.cancel.is_set(): raise Cancelled('Cancelled by operator')
        if time.monotonic()>=self.deadline: raise BudgetStop('Stage time limit reached')
        self.proc.stdin.write(json.dumps({'name':name,'arguments':args})+'\n'); self.proc.stdin.flush()
        sel=selectors.DefaultSelector(); sel.register(self.proc.stdout,selectors.EVENT_READ)
        try:
            last_tick=0.
            while True:
                if self.cancel.is_set(): raise Cancelled('Cancelled by operator')
                if time.monotonic()>=self.deadline: raise BudgetStop('Stage time limit reached during tool execution')
                if time.monotonic()-last_tick>=2:
                    self.tick();last_tick=time.monotonic()
                if sel.select(.2):
                    line=self.proc.stdout.readline()
                    if not line: raise RuntimeError('Sandbox stopped; inspect sandbox.log (possible memory limit)')
                    r=json.loads(line)
                    return r['result'] if r['ok'] else {'error':r['error']}
        finally: sel.close()
    def close(self):
        for p in (self.net,self.proc):
            if p and p.poll() is None:
                if p is self.proc:
                    try: os.killpg(p.pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                else: p.kill()
                try: p.wait(timeout=5)
                except subprocess.TimeoutExpired: pass
        if self.proc:
            for f in (self.proc.stdin,self.proc.stdout):
                if f: f.close()

