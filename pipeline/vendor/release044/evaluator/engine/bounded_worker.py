"""Single sequential CAD worker, retained caches, hard local time bounds.

No model/key access. A timeout kills and joins the worker before any successor.
The caller keeps the declared state and completed certificates. A subsequent
worker inherits only the parent state; timed-out work never becomes evidence.
"""
import multiprocessing as mp
import os,signal,time,ctypes
from outcomes import IntegrityFailure,reraise_protected

class LocalTimeout(TimeoutError):pass

def _serve(fn,pipe,parent):
    # A parent deadline/cancellation must not leave an orphan CAD worker.
    if ctypes.CDLL(None).prctl(1,signal.SIGKILL,0,0,0)!=0:os._exit(71)
    if os.getppid()!=parent:os._exit(72)
    try:
        while True:
            request=pipe.recv()
            if request is None:return
            try:
                result=fn(*request)
                pipe.send(('ok',result))
            except BaseException as exc:
                protected=False
                try:reraise_protected(exc)
                except BaseException:protected=True
                pipe.send(('protected' if protected else 'error',type(exc).__name__,str(exc)))
    except (EOFError,BrokenPipeError):pass
    finally:pipe.close()

class Worker:
    def __init__(self,fn):self.fn=fn;self.process=None;self.pipe=None
    def start(self):
        a,b=mp.get_context('fork').Pipe();self.pipe=a
        self.process=mp.get_context('fork').Process(target=_serve,args=(self.fn,b,os.getpid()),daemon=True)
        self.process.start();b.close()
    def close(self):
        if self.process is not None:
            if self.process.is_alive():self.process.kill()
            self.process.join();self.process.close();self.process=None
        if self.pipe is not None:self.pipe.close();self.pipe=None
    def call(self,args,seconds):
        if seconds<=0:raise LocalTimeout('Local CAD budget exhausted before query')
        if self.process is None:self.start()
        try:
            self.pipe.send(args)
            if not self.pipe.poll(seconds):raise LocalTimeout('Local CAD query deadline exceeded after %.3fs'%seconds)
            response=self.pipe.recv()
            if response[0]=='protected':
                if response[1]=='KeyboardInterrupt':raise KeyboardInterrupt(response[2])
                if response[1]=='SystemExit':raise SystemExit(response[2])
                raise IntegrityFailure('INTEGRITY_HALT '+response[1]+': '+response[2])
            if response[0]=='error':raise RuntimeError(response[1]+': '+response[2])
            return response[1]
        except BaseException:
            self.close();raise
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
