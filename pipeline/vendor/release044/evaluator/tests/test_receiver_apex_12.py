import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from cad_predicates import receiver_legacy_termination as receiver

def fixture(apex_radius=0.,perforation=None,shoulder=False,remote=False):
    body=Part.makeCylinder(4,8)
    start=5 if remote else 4
    cone=Part.makeCone(.8 if shoulder else 1,apex_radius,1,A.Vector(0,0,start))
    void=Part.makeCylinder(1,4).fuse(cone)
    if perforation=='axial':void=void.fuse(Part.makeCylinder(.05,4,A.Vector(0,0,4.5)))
    if perforation=='lateral':void=void.fuse(Part.makeBox(5,.2,.2,A.Vector(0,-.1,4.4)))
    body=body.cut(void)
    i=next(i for i,f in enumerate(body.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-1)<1e-8)
    return body,dict(face='body:Face'+str(i),insertion_axis=[0,0,1],through=False,thread='M2',insert_length_mm=3)

class ApexTests(unittest.TestCase):
    def test_exact_apex_closed(self):
        b,r=fixture();v=receiver({'body':b},r)
        self.assertEqual(v['verdict'],'YES',str(v))
        p=v['evidence']['termination']['continuation']
        self.assertEqual(p['terminal_kind'],'closed_apex');self.assertFalse(p['engagement_length_extended'])
    def test_apex_does_not_extend_thread_length(self):
        b,r=fixture();r['insert_length_mm']=4.5
        self.assertEqual(receiver({'body':b},r)['verdict'],'NO')
    def test_false_through_is_submission_error(self):
        b,r=fixture();r['through']=True
        self.assertEqual(receiver({'body':b},r)['category'],'SUBMISSION_ERROR')
    def test_apex_axial_perforation_not_closed(self):
        b,r=fixture(perforation='axial')
        self.assertNotEqual(receiver({'body':b},r)['verdict'],'YES')
    def test_apex_lateral_perforation_not_closed(self):
        b,r=fixture(perforation='lateral')
        self.assertNotEqual(receiver({'body':b},r)['verdict'],'YES')
    def test_shoulder_to_apex(self):
        b,r=fixture(shoulder=True);v=receiver({'body':b},r)
        self.assertEqual(v['verdict'],'YES',str(v));self.assertTrue(v['evidence']['termination']['continuation']['shoulder_faces'])
    def test_truncated_tip_remains_capped_model(self):
        b,r=fixture(apex_radius=.3);v=receiver({'body':b},r)
        self.assertEqual(v['verdict'],'YES');self.assertEqual(v['evidence']['termination']['continuation']['terminal_kind'],'planar_cap')
    def test_remote_cone_never_joins_bore(self):
        b,r=fixture(remote=True);v=receiver({'body':b},r)
        self.assertEqual(v['verdict'],'YES')
        self.assertTrue(v['evidence']['blocked_beyond_end'])
        self.assertNotIn('continuation',v['evidence']['termination'])
    def test_rotated_and_translated(self):
        b,r=fixture();rot=A.Rotation(A.Vector(1,2,3),137)
        b.Placement=A.Placement(A.Vector(4,-7,9),rot);r['insertion_axis']=list(rot.multVec(A.Vector(0,0,1)))
        self.assertEqual(receiver({'body':b},r)['verdict'],'YES')
    def test_reversed_axis(self):
        b,r=fixture();rot=A.Rotation(A.Vector(1,0,0),180)
        b.Placement=A.Placement(A.Vector(0,0,12),rot);r['insertion_axis']=[0,0,-1]
        self.assertEqual(receiver({'body':b},r)['verdict'],'YES')

if __name__=='__main__':unittest.main()
