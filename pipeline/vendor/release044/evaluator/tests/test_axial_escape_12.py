import sys,unittest,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part,numpy as np
from support_network import Network
from bearing_nominal_network import DOFS
from axial_escape import certify,restricted_witnesses
from bearing_support import escape_certificate

def fixture(obstacle=False,ground_obstacle=False,flange=False,transform=False):
    sh={'owner':Part.makeCylinder(1,2),
        'ring':Part.makeCylinder(2,1).cut(Part.makeCylinder(1,1))}
    if obstacle:sh['obstacle']=Part.makeCylinder(.8,1,A.Vector(0,0,2))
    if flange:sh['owner']=sh['owner'].fuse(Part.makeCylinder(2.5,1,A.Vector(0,0,-1)))
    sh={n:s.Solids[0] for n,s in sh.items()}
    axis=[0,0,1];point=[0,0,0]
    if transform:
        rot=A.Rotation(A.Vector(1,2,3),67);pl=A.Placement(A.Vector(7,-11,3),rot)
        for s in sh.values():s.Placement=pl
        axis=list(rot.multVec(A.Vector(*axis)));point=list(pl.multVec(A.Vector()))
    net=Network({n:list(s.CenterOfMass) for n,s in sh.items()})
    net.joint('ring',None,axis,point,DOFS,'fixture')
    net.joint('owner','ring',axis,point,['tx','ty','rx','ry','rz'],'seat')
    if ground_obstacle:net.joint('obstacle',None,axis,point,DOFS,'obstacle_fixture')
    w=dict(body_twists={n:dict(translation=axis if n=='owner' else [0,0,0],rotation_per_mm=[0,0,0]) for n in sh})
    return sh,net,axis,point,w

class EscapeTests(unittest.TestCase):
    def run_case(self,**kw):
        sh,net,a,p,w=fixture(**kw);return certify(sh,net,'ring','owner',a,p,w,-1)
    def test_owner_can_withdraw_from_stationary_ring(self):
        r=self.run_case();self.assertEqual(r['verdict'],'NO');self.assertEqual(r['moving'],['owner'])
        self.assertLess(r['endpoint_axial_overlap_mm'],0)
    def test_original_ring_moves_case(self):
        sh,n,a,p,w=fixture();n.eq=[];n.labels=[]
        n.joint('owner',None,a,p,DOFS,'fixture')
        n.joint('ring','owner',a,p,['tx','ty','rx','ry','rz'],'seat')
        w['body_twists']['owner']['translation']=[0,0,0];w['body_twists']['ring']['translation']=[0,0,-1]
        r=certify(sh,n,'ring','owner',a,p,w,-1);self.assertEqual(r['verdict'],'NO');self.assertEqual(r['moving'],['ring'])
    def test_unfixed_obstacle_can_join_verified_group(self):
        r=self.run_case(obstacle=True);self.assertEqual(r['verdict'],'NO')
        self.assertEqual(r['moving'],['obstacle','owner']);self.assertEqual(len(r['search_history']),2)
    def test_grounded_obstacle_cannot_join(self):
        self.assertIsNone(self.run_case(obstacle=True,ground_obstacle=True))
    def test_blocking_ring_cannot_be_silently_moved(self):
        self.assertIsNone(self.run_case(flange=True))
    def test_unknown_sweep_does_not_certify(self):
        from unittest.mock import patch
        with patch('axial_escape.operation',return_value=dict(category='EXECUTION_ERROR',verdict=None,evidence={})):
            self.assertIsNone(self.run_case())
    def test_rotating_candidate_is_not_linear_escape(self):
        sh,n,a,p,w=fixture();w['body_twists']['owner']['rotation_per_mm']=[0,0,.1]
        self.assertIsNone(certify(sh,n,'ring','owner',a,p,w,-1))
    def test_lateral_candidate_rejected(self):
        sh,n,a,p,w=fixture();w['body_twists']['owner']['translation']=[.1,0,1]
        self.assertIsNone(certify(sh,n,'ring','owner',a,p,w,-1))
    def test_full_unilateral_network_checked_after_expansion(self):
        sh,n,a,p,w=fixture(obstacle=True);n.ub.append(n.row('obstacle',None,a,p))
        self.assertIsNone(certify(sh,n,'ring','owner',a,p,w,-1))
    def test_initial_witness_not_trusted(self):
        sh,n,a,p,w=fixture();n.eq.append(n.row('owner',None,a,p))
        self.assertIsNone(certify(sh,n,'ring','owner',a,p,w,-1))
    def test_world_frame_independent(self):
        r=self.run_case(obstacle=True,transform=True);self.assertEqual(r['verdict'],'NO')
    def test_support_wrapper_accepts_owner_motion(self):
        sh,n,a,p,w=fixture();self.assertEqual(escape_certificate(sh,n,'ring','owner',a,p)['verdict'],'NO')
    def test_alternative_witness_does_not_add_restraints(self):
        sh,n,a,p,w=fixture();before=[x.copy() for x in n.eq];ubs=[x.copy() for x in n.ub]
        ws=list(restricted_witnesses(n,'ring','owner',a,p,-1))
        self.assertTrue(any(certify(sh,n,'ring','owner',a,p,x,-1) is not None for x in ws))
        self.assertEqual(len(n.eq),len(before));self.assertEqual(len(n.ub),len(ubs))
        for x,y in zip(n.eq,before):np.testing.assert_array_equal(x,y)
    def test_infeasible_restricted_search_is_not_retention(self):
        sh,n,a,p,w=fixture();n.joint('owner',None,a,p,DOFS,'fixed_owner')
        self.assertEqual(list(restricted_witnesses(n,'ring','owner',a,p,-1)),[])
    def test_closed_finite_path_remains_gap(self):
        from bearing_support import Gap
        sh,n,a,p,w=fixture();n.eq=[];n.labels=[]
        sh['owner']=sh['owner'].fuse(Part.makeCylinder(2.5,1,A.Vector(0,0,-1))).fuse(Part.makeCylinder(2.5,1,A.Vector(0,0,1))).Solids[0]
        n=Network({k:list(v.CenterOfMass) for k,v in sh.items()})
        n.joint('owner',None,a,p,DOFS,'fixture');n.joint('ring','owner',a,p,['tx','ty','rx','ry','rz'],'seat')
        with self.assertRaises(Gap):escape_certificate(sh,n,'ring','owner',a,p)

if __name__=='__main__':unittest.main()
