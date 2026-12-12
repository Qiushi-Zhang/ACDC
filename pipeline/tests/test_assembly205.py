import unittest,sys,random,time,tempfile,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vendor/release044/evaluator/engine'))
from assembly_bounds import separated
from bounded_worker import Worker,LocalTimeout
from outcomes import IntegrityFailure,answer,unavailable
from assembly_outcome import summarize

class Bounds(unittest.TestCase):
 def test_swept_box_covers_interior_not_just_endpoints(self):
  self.assertIsNone(separated((0,0,0,1,1,1),(5,0,0,6,1,1),(0,0,0),(10,0,0)))
 def test_nominal_touch_not_excluded(self):
  self.assertIsNone(separated((0,0,0,1,1,1),(1,0,0,2,1,1),(0,0,0),(0,0,0)))
 def test_guard_not_clearance_permission(self):
  self.assertIsNone(separated((0,0,0,1,1,1),(1.0000005,0,0,2,1,1),(0,0,0),(0,0,0)))
 def test_obstacle_offset(self):
  self.assertIsNone(separated((0,0,0,1,1,1),(10,0,0,11,1,1),(0,0,0),(0,0,0),(-10,0,0)))
 def test_invalid_inputs(self):
  for a in [(0,0,0,-1,1,1),(float('nan'),0,0,1,1,1)]:
   with self.assertRaises(ValueError):separated(a,(0,0,0,1,1,1),(0,0,0),(1,0,0))
 def test_random_exclusions_are_conservative(self):
  r=random.Random(205)
  for _ in range(2000):
   a=tuple(r.uniform(-10,10) for i in range(3));a+=tuple(v+r.uniform(.1,5) for v in a)
   b=tuple(r.uniform(-10,10) for i in range(3));b+=tuple(v+r.uniform(.1,5) for v in b)
   start=tuple(r.uniform(-5,5) for i in range(3));end=tuple(r.uniform(-5,5) for i in range(3));offset=(2.,-3.,1.)
   cert=separated(a,b,start,end,offset)
   if cert:
    for t in (0,.01,.25,.5,.75,.99,1):
     q=[start[i]*(1-t)+end[i]*t for i in range(3)]
     self.assertTrue(any(a[i]+q[i]>b[i+3]+offset[i] or a[i+3]+q[i]<b[i]+offset[i] for i in range(3)))

class Isolation(unittest.TestCase):
 def test_cache_survives_sequential_calls(self):
  state=[]
  def fn(x):state.append(x);return list(state)
  with Worker(fn) as w:
   self.assertEqual(w.call((1,),1),[1]);self.assertEqual(w.call((2,),1),[1,2])
  self.assertEqual(state,[])
 def test_timeout_kills_and_next_call_runs(self):
  def fn(delay):time.sleep(delay);return os.getpid()
  with Worker(fn) as w:
   with self.assertRaises(LocalTimeout):w.call((3,),.03)
   self.assertIsNone(w.process);self.assertIsInstance(w.call((0,),1),int)
 def test_exception_does_not_become_clearance(self):
  def fn():raise ValueError('bad Boolean')
  with Worker(fn) as w:
   with self.assertRaisesRegex(RuntimeError,'ValueError: bad Boolean'):w.call((),1)
 def test_protected_fault_propagates(self):
  def fn():raise IntegrityFailure('bad input hash')
  with Worker(fn) as w:
   with self.assertRaises(IntegrityFailure):w.call((),1)
 def test_keyboard_cancellation_propagates(self):
  def fn():raise KeyboardInterrupt('user stop')
  with Worker(fn) as w:
   with self.assertRaises(KeyboardInterrupt):w.call((),1)
 def test_zero_budget_starts_no_worker(self):
  with Worker(lambda:1) as w:
   with self.assertRaises(LocalTimeout):w.call((),0)
   self.assertIsNone(w.process)
 def test_worker_crash_is_not_pass(self):
  with Worker(lambda:os._exit(2)) as w:
   with self.assertRaises(EOFError):w.call((),1)
 def test_conjunction_retains_failure_and_unknown(self):
  a=dict(answer('NO','part_motion',{'witness':1}),operation='a')
  b=dict(unavailable('EXECUTION_ERROR','part_motion',{'reason':'timeout'}),operation='b')
  result=summarize(['a','b'],[a,b]);self.assertEqual(result['verdict'],'NO');self.assertFalse(result['evidence']['coverage_complete'])

if __name__=='__main__':unittest.main()
