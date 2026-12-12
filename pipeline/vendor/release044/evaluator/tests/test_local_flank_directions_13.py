import math,sys,unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'engine'))
import bootstrap;bootstrap.activate()
sys.path.insert(0,str(R/'fem'))
from config import LEGACY
sys.path.insert(0,str(LEGACY))
import FreeCAD as A
import Part
import numpy as np
from gear_direction import contact_direction,angle_from_normals

class LocalFlankDirections(unittest.TestCase):
    def patch(self,angle,azimuth,sign,radial):
        er=np.array([math.cos(azimuth),math.sin(azimuth),0.])
        et=np.array([-er[1],er[0],0.]);a=math.radians(angle)
        expected=radial*er*math.sin(a)+sign*et*math.cos(a)
        face=Part.makePlane(2,2,A.Vector(*(10*er)),A.Vector(*expected))
        shape=Part.makeCompound([face]);point=list(face.CenterOfMass)
        direction,proof=contact_direction(shape,dict(axis_xy_mm=[0,0],radii_mm=[5,15],axial_range_mm=[-5,5]),point,er,et,sign,radial)
        np.testing.assert_allclose(direction,expected,atol=1e-12)
        self.assertEqual(proof['faces'],[1]);self.assertFalse(proof['common_stage_pressure_angle_inferred'])
        return direction

    def test_distinct_contacts_keep_independent_measured_directions(self):
        angles=(11.,17.,28.,39.)
        got=[self.patch(a,0.,1,1) for a in angles]
        np.testing.assert_allclose([math.degrees(math.atan2(n[0],n[1])) for n in got],angles,atol=1e-10)

    def test_rotations_and_both_mesh_and_torque_signs(self):
        for az in (.2,1.3,2.4,4.8):
            for sign in (-1,1):
                for radial in (-1,1):self.patch(27.,az,sign,radial)

    def test_opposite_torque_signs_can_have_distinct_local_flanks(self):
        a=self.patch(18.,.8,1,1);b=self.patch(34.,.8,-1,1)
        self.assertGreater(float(np.linalg.norm(a+b)),.1)

    def test_no_default_or_averaging_when_local_normal_is_ambiguous(self):
        with self.assertRaisesRegex(ValueError,'one measured normal'):
            angle_from_normals([[.6,.8,0],[.8,.6,0]],[1,0,0],[0,1,0],1,1)

    def test_missing_compressive_patch_still_rejected(self):
        face=Part.makePlane(2,2,A.Vector(10,0,0),A.Vector(.6,-.8,0))
        with self.assertRaisesRegex(ValueError,'compressively oriented'):
            contact_direction(Part.makeCompound([face]),dict(axis_xy_mm=[0,0],radii_mm=[5,15],axial_range_mm=[-5,5]),list(face.CenterOfMass),[1,0,0],[0,1,0],1,1)

    def test_symmetric_legacy_angle_is_unchanged(self):
        for sign in (-1,1):self.patch(20.,0.,sign,1)

if __name__=='__main__':unittest.main()
