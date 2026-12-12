import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'engine'),str(ROOT/'tests')]
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
import numpy as np
from unittest.mock import patch
from test_conical_contact_4 import Conical
from conical_subset import measure_subset
from conical_contact import certificate,ConicalGap

class InterruptedCone(unittest.TestCase):
 def fixture(self,angle=270,axial=True,rotation=None):
  h,s,n,faces,axis,p=Conical().fixture(axial,rotation)
  sector=Part.makeCone(1,2,1,A.Vector(),A.Vector(0,0,1),angle)
  if rotation:sector.Placement=A.Placement(A.Vector(8,-3,5),rotation)
  f=next(f for f in sector.Faces if type(f.Surface).__name__=='Cone')
  return n,[f,faces[1]],axis,p
 def verify(self,proof):
  q=proof['contact_subset'];rows=np.array([p['reduced_normal_row'] for p in q['points']]);self.assertEqual(len(q['dual_certificates']),8)
  for c in q['dual_certificates']:
   lam=np.array(c['multipliers']);self.assertGreaterEqual(min(lam),-1e-12);np.testing.assert_allclose(rows.T@lam,c['target'],atol=1e-9)
  self.assertFalse(q['missing_contact_added']);self.assertFalse(q['physical_geometry_changed'])
 def test_interrupted_more_than_half_circle_can_close(self):
  n,f,ax,p=self.fixture();r=certificate(n,n.null(),'head','seat',*f);self.verify(r)
  n.joint('head','seat',r['axis'],r['point_mm'],r['locks'],'verified-cone')
  self.assertEqual(n.query('q','head','seat',ax,p,['rz'],True)['verdict'],'YES')
 def test_half_circle_is_not_filled(self):
  n,f,ax,p=self.fixture(180)
  with self.assertRaises(ValueError):measure_subset(*f)
 def test_quarter_circle_is_not_filled(self):
  n,f,ax,p=self.fixture(90)
  with self.assertRaises(ValueError):measure_subset(*f)
 def test_missing_independent_axial_restraint_stays_gap(self):
  n,f,ax,p=self.fixture(axial=False)
  with self.assertRaisesRegex(ConicalGap,'axial restraint'):certificate(n,n.null(),'head','seat',*f)
 def test_arbitrary_world_frame(self):
  n,f,ax,p=self.fixture(rotation=A.Rotation(A.Vector(1,3,2),137));r=certificate(n,n.null(),'head','seat',*f);self.verify(r)
 def test_reversed_contact_order(self):
  n,f,ax,p=self.fixture();r=certificate(n,n.null(),'seat','head',*reversed(f));self.verify(r)
 def test_no_torsional_constraint_granted(self):
  n,f,ax,p=self.fixture();r=certificate(n,n.null(),'head','seat',*f);self.assertEqual(r['locks'],['tx','ty','rx','ry']);self.assertLess(r['contact_subset']['max_axial_spin_coefficient'],1e-9)
 def test_clearance_is_not_contact(self):
  n,f,ax,p=self.fixture();f[1].translate(A.Vector(.01,0,0))
  with self.assertRaises(ValueError):measure_subset(*f)
 def test_same_oriented_faces_rejected(self):
  n,f,ax,p=self.fixture()
  with self.assertRaises(ValueError):measure_subset(f[0],f[0])
 def test_solver_failure_is_gap_not_closure(self):
  n,f,ax,p=self.fixture()
  class Bad:status=4;x=None
  with patch('conical_subset.linprog',return_value=Bad()):
   with self.assertRaises(ValueError):measure_subset(*f)
 def test_fake_solver_success_fails_independent_residual(self):
  n,f,ax,p=self.fixture()
  def bad(c,**kwargs):
   class Result:status=0;x=np.zeros(len(c))
   return Result()
  with patch('conical_subset.linprog',side_effect=bad):
   with self.assertRaisesRegex(ValueError,'numerical bounds'):measure_subset(*f)
