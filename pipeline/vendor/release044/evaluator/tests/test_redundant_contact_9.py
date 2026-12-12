import sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from support_network import Network
from redundant_contact import certificate
from bearing_nominal_network import DOFS
class Tests(unittest.TestCase):
 def shapes(self):
  return {'ring':Part.makeCylinder(2.5,2.5).cut(Part.makeCylinder(1.8,2.5)).Solids[0], 'sleeve':Part.makeCylinder(4,2.5,A.Vector(0,0,2.5)).cut(Part.makeCylinder(2.5,2.5,A.Vector(0,0,2.5))).Solids[0]}
 def setup_net(self,sh,locks):
  n=Network({k:list(s.CenterOfMass) for k,s in sh.items()});n.joint('ring','sleeve',[0,0,1],[0,0,2.5],locks,'measured');return n
 def test_fixed_contact(self):
  s=self.shapes();n=self.setup_net(s,DOFS);r=certificate(n,n.null(),'ring','sleeve',s);self.assertEqual(r['relative_motion_rank'],0)
 def test_coaxial_end_transition(self):
  s=self.shapes();n=self.setup_net(s,['tx','ty','rx','ry','rz']);r=certificate(n,n.null(),'ring','sleeve',s);self.assertEqual(r['relative_motion_rank'],1);self.assertEqual(len(r['checks']),2)
 def test_reverse_order(self):
  s=self.shapes();n=self.setup_net(s,['tx','ty','rx','ry','rz']);self.assertIsNotNone(certificate(n,n.null(),'sleeve','ring',s))
 def test_axial_stop_is_not_redundant(self):
  s=self.shapes();s['sleeve']=Part.makeCylinder(4,2.5,A.Vector(0,0,2.5));n=self.setup_net(s,['tx','ty','rx','ry','rz']);self.assertIsNone(certificate(n,n.null(),'ring','sleeve',s))
 def test_relative_spin_not_discarded(self):
  s=self.shapes();n=self.setup_net(s,['tx','ty','tz','rx','ry']);self.assertIsNone(certificate(n,n.null(),'ring','sleeve',s))
 def test_two_free_translations_not_discarded(self):
  s=self.shapes();n=self.setup_net(s,['tx','rx','ry','rz']);self.assertIsNone(certificate(n,n.null(),'ring','sleeve',s))
 def test_narrow_local_obstruction_detected(self):
  s=self.shapes();stop=Part.makeCylinder(4,.002,A.Vector(0,0,2.505));s['sleeve']=s['sleeve'].fuse(stop).Solids[0];n=self.setup_net(s,['tx','ty','rx','ry','rz']);self.assertIsNone(certificate(n,n.null(),'ring','sleeve',s))
 def test_rigid_transform(self):
  s=self.shapes();rot=A.Rotation(A.Vector(1,2,3),37);tr=A.Vector(13,-4,7);place=A.Placement(tr,rot)
  for shape in s.values():shape.Placement=place
  axis=list(rot.multVec(A.Vector(0,0,1)));pt=list(place.multVec(A.Vector(0,0,2.5)));n=Network({k:list(v.CenterOfMass) for k,v in s.items()});n.joint('ring','sleeve',axis,pt,['tx','ty','rx','ry','rz'],'measured');self.assertIsNotNone(certificate(n,n.null(),'ring','sleeve',s))
 def test_contradictory_sweep_unknown_is_not_accepted(self):
  import redundant_contact
  from unittest.mock import patch
  s=self.shapes();n=self.setup_net(s,['tx','ty','rx','ry','rz'])
  with patch.object(redundant_contact,'pair',return_value={'category':'EXECUTION_ERROR','verdict':None}):self.assertIsNone(certificate(n,n.null(),'ring','sleeve',s))
if __name__=='__main__':unittest.main()
