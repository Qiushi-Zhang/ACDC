import sys,unittest,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
E=Path(__file__).resolve().parents[1]/'engine';sys.path.insert(0,str(E))
import bootstrap;bootstrap.activate()
import support_network as m
class Tests(unittest.TestCase):
 def setUp(self):
  self.n=m.Network({'a':[0,0,0]});self.row=self.n.row('a',None,[1,0,0],[0,0,0]);self.original=m.linprog
 def fake(self,x):return SimpleNamespace(status=0,x=np.array(x),message='mock inaccurate success')
 def test_inaccurate_success_retries_same_problem(self):
  def wrapped(*args,**kw):
   if kw['method']=='highs':return self.fake([0]*6)
   self.assertFalse(kw['options']['presolve']);return self.original(*args,**kw)
  with patch.object(m,'linprog',side_effect=wrapped):r=self.n.motion(self.row)
  self.assertTrue(r['available']);self.assertEqual(r['solver'],'highs-ds-without-presolve');self.assertLess(r['equality_residual'],1e-7)
 def test_two_bad_witnesses_raise(self):
  with patch.object(m,'linprog',return_value=self.fake([0]*6)):
   with self.assertRaises(ArithmeticError):self.n.motion(self.row)
 def test_nonfinite_witness_retries(self):
  with patch.object(m,'linprog',side_effect=[self.fake([float('nan')]*6),self.original(np.zeros(6),A_eq=[self.row],b_eq=[1],bounds=[(None,None)]*6)]):r=self.n.motion(self.row)
  self.assertTrue(r['available'])
 def test_unilateral_violation_retries(self):
  self.n.ub=[self.n.row('a',None,[0,1,0],[0,0,0])]
  def wrapped(*args,**kw):return self.fake([1,2,0,0,0,0]) if kw['method']=='highs' else self.original(*args,**kw)
  with patch.object(m,'linprog',side_effect=wrapped):r=self.n.motion(self.row)
  self.assertLessEqual(r['unilateral_residual'],1e-7)
 def test_unknown_both_raises(self):
  with patch.object(m,'linprog',return_value=SimpleNamespace(status=4,message='unknown')):
   with self.assertRaises(ArithmeticError):self.n.motion(self.row)
 def test_valid_not_retried(self):
  with patch.object(m,'linprog',wraps=self.original) as f:r=self.n.motion(self.row)
  self.assertTrue(r['available']);self.assertEqual(f.call_count,1)
 def test_constrained_infeasible(self):
  self.n.eq=[self.row];self.assertFalse(self.n.motion(self.row)['available'])
 def test_actual_measured_lp(self):
  d=json.loads((Path('/home/qiushi/Documents/Codex/2026-11-20/read-home-qiushi-documents-codex-2026/work/diagnose_network_9.json.failed_lp.json')).read_text());n=self.n
  n.size=len(d['bounds']);n.names=['w'+str(i) for i in range(n.size//6)];n.idx={k:6*i for i,k in enumerate(n.names)}
  n.eq=[np.array(r) for r in d['A_eq'][:-1]];n.ub=[np.array(r) for r in d['A_ub']]
  r=n.motion(np.array(d['A_eq'][-1]),d['b_eq'][-1]);self.assertTrue(r['available']);self.assertLess(r['equality_residual'],1e-7)
if __name__=='__main__':unittest.main()
