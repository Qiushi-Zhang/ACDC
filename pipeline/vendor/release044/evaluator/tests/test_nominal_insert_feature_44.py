"""Local nominal insert recognition must not depend on remote termination."""
import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine'))
import bootstrap
bootstrap.activate()
import FreeCAD as A, Part
from cad_predicates import receiver, receiver_legacy_termination
from adapters import nominal_receiver, installed_thread

def fixture(kind='step',diameter=2.,length=3.,offset=0.,through=True):
    body=Part.makeCylinder(4,8)
    void=Part.makeCylinder(diameter/2,4)
    if kind=='step':void=void.fuse(Part.makeCylinder(2,2,A.Vector(0,0,4)))
    if kind=='cone':void=void.fuse(Part.makeCone(diameter/2,.3,1.2,A.Vector(0,0,4)))
    if kind=='open':void=void.fuse(Part.makeCylinder(.3,5,A.Vector(0,0,4)))
    if kind=='lateral':
        void=void.fuse(Part.makeCone(diameter/2,.3,1.2,A.Vector(0,0,4))).fuse(Part.makeBox(5,.2,.3,A.Vector(0,-.1,4.4)))
    body=body.cut(void)
    i=next(i for i,f in enumerate(body.Faces,1) if type(f.Surface).__name__=='Cylinder' and f.Orientation=='Reversed' and abs(f.Surface.Radius-diameter/2)<1e-7)
    return {'body':body},dict(face='body:Face'+str(i),thread='M2',insert_length_mm=length,installed_offset_mm=offset,insertion_axis=[0,0,1],through=through)

class NominalInsertFeature(unittest.TestCase):
    def test_original_failure_family_now_local_nominal_feature(self):
        sh,r=fixture()
        self.assertEqual(receiver_legacy_termination(sh,r)['category'],'PIPELINE_GAP')
        v=receiver(sh,r)
        self.assertEqual(v['verdict'],'YES')
        self.assertEqual(v['evidence']['depth_mm'],4)
        self.assertEqual(v['evidence']['termination']['status'],'DECLARED_NOT_GEOMETRICALLY_CERTIFIED')
    def test_remote_end_families_and_both_intent_flags(self):
        for kind in ['step','cone','open','lateral','flat']:
            for intent in [False,True]:
                with self.subTest(kind=kind,through=intent):
                    sh,r=fixture(kind,through=intent)
                    self.assertEqual(nominal_receiver({'shapes':sh},r)['verdict'],'YES')
    def test_insert_must_fit_installed_interval(self):
        for length,offset in [(4.5,0),(3,2),(3,-.1),(1,0)]:
            sh,r=fixture(length=length,offset=offset)
            self.assertEqual(nominal_receiver({'shapes':sh},r)['verdict'],'NO')
    def test_wrong_diameter_and_thread_remain_no(self):
        sh,r=fixture(diameter=2.4)
        self.assertEqual(receiver(sh,r)['verdict'],'NO')
        sh,r=fixture();r['thread']='M3'
        self.assertEqual(receiver(sh,r)['verdict'],'NO')
    def test_wrong_axis_still_no(self):
        sh,r=fixture();r['insertion_axis']=[1,0,0]
        self.assertEqual(receiver(sh,r)['verdict'],'NO')
    def test_world_transform_preserves_nominal_result(self):
        sh,r=fixture('lateral');rot=A.Rotation(A.Vector(1,2,3),137)
        sh['body'].Placement=A.Placement(A.Vector(7,-4,2),rot)
        r['insertion_axis']=list(rot.multVec(A.Vector(0,0,1)))
        self.assertEqual(receiver(sh,r)['verdict'],'YES')
    def test_physical_screw_penetration_not_waived_by_through_flag(self):
        sh,r=fixture('flat');screw=Part.makeCylinder(1,5)
        sh['screw']=screw
        sf=next(i for i,f in enumerate(screw.Faces,1) if type(f.Surface).__name__=='Cylinder')
        args=dict(screw_face='screw:Face'+str(sf),receiver_face=r['face'],insertion_axis=[0,0,1],screw_thread='M2',receiver_thread='M2',through=True,insert_offset_mm=0,insert_length_mm=3)
        v=installed_thread({'shapes':sh},args)
        self.assertEqual(v['verdict'],'NO')
        self.assertEqual(v['evidence']['reason'],'Actual screw intersects receiver material')
    def test_nonpenetrating_screw_retains_credit(self):
        sh,r=fixture('flat');screw=Part.makeCylinder(1,3)
        sh['screw']=screw
        sf=next(i for i,f in enumerate(screw.Faces,1) if type(f.Surface).__name__=='Cylinder')
        args=dict(screw_face='screw:Face'+str(sf),receiver_face=r['face'],insertion_axis=[0,0,1],screw_thread='M2',receiver_thread='M2',through=True,insert_offset_mm=0,insert_length_mm=3)
        self.assertEqual(installed_thread({'shapes':sh},args)['verdict'],'YES')

if __name__=='__main__':unittest.main()
