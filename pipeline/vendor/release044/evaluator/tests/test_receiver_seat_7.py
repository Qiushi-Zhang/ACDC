import sys,math,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from cad_predicates import receiver_legacy_termination as receiver
from bearing_nominal_cad import seat_pair
from split_seat import certificate,SplitSeatGap

def bore(through=False,perforated=False,remote=False):
    body=Part.makeCylinder(4,8)
    void=Part.makeCylinder(1,4)
    if through:void=void.fuse(Part.makeCylinder(.3,5,A.Vector(0,0,4)))
    elif remote:void=void.fuse(Part.makeCylinder(2,2,A.Vector(0,0,4)))
    else:void=void.fuse(Part.makeCone(1,.3,1.2,A.Vector(0,0,4)))
    if perforated:void=void.fuse(Part.makeCylinder(.15,6,A.Vector(0,0,5)))
    body=body.cut(void)
    i=next(i for i,f in enumerate(body.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-1)<1e-6)
    return body,dict(face='body:Face'+str(i),insertion_axis=[0,0,1],through=False,thread='M2',insert_length_mm=3)

class Receiver(unittest.TestCase):
    def test_closed_conical_end(self):
        b,r=bore();v=receiver({'body':b},r);self.assertEqual(v['verdict'],'YES');self.assertFalse(v['evidence']['termination']['continuation']['engagement_length_extended'])
    def test_cone_not_engagement(self):
        b,r=bore();r['insert_length_mm']=4.5;self.assertEqual(receiver({'body':b},r)['verdict'],'NO')
    def test_exact_shoulder_between_bore_and_cone(self):
        b=Part.makeCylinder(4,8).cut(Part.makeCylinder(1,4).fuse(Part.makeCone(.8,.3,1.2,A.Vector(0,0,4))))
        i=next(i for i,f in enumerate(b.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-1)<1e-6)
        r=dict(face='body:Face'+str(i),insertion_axis=[0,0,1],through=False,thread='M2',insert_length_mm=3)
        v=receiver({'body':b},r);self.assertEqual(v['verdict'],'YES');self.assertTrue(v['evidence']['termination']['continuation']['shoulder_faces'])
    def test_broken_cone_wall_stays_unresolved(self):
        b,r=bore();b=b.cut(Part.makeBox(5,.2,.3,A.Vector(0,-.1,4.4)))
        i=next(i for i,f in enumerate(b.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-1)<1e-6);r['face']='body:Face'+str(i)
        self.assertEqual(receiver({'body':b},r)['category'],'PIPELINE_GAP')
    def test_wrong_through_declaration(self):
        b,r=bore();r['through']=True;self.assertEqual(receiver({'body':b},r)['category'],'SUBMISSION_ERROR')
    def test_open_channel_not_blind(self):
        b,r=bore(True);self.assertNotEqual(receiver({'body':b},r)['verdict'],'YES')
    def test_perforated_cap_not_blind(self):
        b,r=bore(perforated=True);self.assertNotEqual(receiver({'body':b},r)['verdict'],'YES')
    def test_unrecognized_terminal_stays_gap(self):
        b,r=bore(remote=True);self.assertEqual(receiver({'body':b},r)['category'],'PIPELINE_GAP')
    def test_reversed_rotated_world_axis(self):
        b,r=bore();rot=A.Rotation(A.Vector(1,2,3),137);b.Placement=A.Placement(A.Vector(7,-3,11),rot);r['insertion_axis']=list(rot.multVec(A.Vector(0,0,1)))
        self.assertEqual(receiver({'body':b},r)['verdict'],'YES')
    def test_simple_through(self):
        b=Part.makeCylinder(4,8).cut(Part.makeCylinder(1,8));i=next(i for i,f in enumerate(b.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-1)<1e-6)
        r=dict(face='body:Face'+str(i),insertion_axis=[0,0,1],through=True,thread='M2',insert_length_mm=3)
        self.assertEqual(receiver({'body':b},r)['verdict'],'YES');r['through']=False;self.assertEqual(receiver({'body':b},r)['category'],'SUBMISSION_ERROR')

def seat(one_side=False,short=False):
    shaft=Part.makeCylinder(2,4)
    ring=Part.makeCylinder(3,4).cut(Part.makeCylinder(2,4))
    # Exact interrupted cylindrical surfaces from four slots.
    for angle in [0,90,180,270]:
        slot=Part.makeBox(4,.4,5,A.Vector(0,-.2,-.5));slot.rotate(A.Vector(),A.Vector(0,0,1),angle);ring=ring.cut(slot)
    if one_side:ring=ring.common(Part.makeBox(4,8,6,A.Vector(0,-4,-1)))
    if short:shaft.translate(A.Vector(0,0,10))
    sh={'shaft':shaft,'ring':ring};refs=[]
    for n in sh:
        i=next(i for i,f in enumerate(sh[n].Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-2)<1e-6)
        refs.append(n+':Face'+str(i))
    fs=[sh[n].Faces[int(r.rsplit(':Face',1)[1])-1] for n,r in zip(sh,refs)]
    return sh,refs,fs

class SplitSeat(unittest.TestCase):
    def test_surrounding_segments(self):
        sh,refs,fs=seat();p=certificate(sh,refs,seat_pair(*fs));self.assertEqual(p['query']['verdict'],'YES');self.assertEqual(len(p['patches']),4)
        for d in ['tz','rz']:self.assertTrue(all(w['available'] for w in p['preserved_freedoms'][d].values()))
    def test_one_sided_contact_not_closed(self):
        sh,refs,fs=seat(True)
        with self.assertRaises(SplitSeatGap):certificate(sh,refs,seat_pair(*fs))
    def test_partial_interference_not_assumed(self):
        sh,refs,fs=seat();m=seat_pair(*fs);m['diametral_clearance_mm']=-.02
        with self.assertRaises(SplitSeatGap):certificate(sh,refs,m)
    def test_positive_axial_engagement_required(self):
        sh,refs,fs=seat(short=True)
        with self.assertRaises(ValueError):seat_pair(*fs)
    def test_world_frame_independence(self):
        sh,refs,fs=seat();rot=A.Rotation(A.Vector(2,3,1),77)
        for s in sh.values():s.Placement=A.Placement(A.Vector(-6,7,3),rot)
        fs=[sh[r.rsplit(':Face',1)[0]].Faces[int(r.rsplit(':Face',1)[1])-1] for r in refs]
        self.assertEqual(certificate(sh,refs,seat_pair(*fs))['query']['verdict'],'YES')

if __name__=='__main__':unittest.main()
