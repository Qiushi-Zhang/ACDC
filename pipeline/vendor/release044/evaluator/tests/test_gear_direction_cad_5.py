import math,sys,unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'engine'))
import bootstrap;bootstrap.activate()
sys.path.insert(0,str(R/'fem'))
from config import LEGACY
sys.path.insert(0,str(LEGACY))
import FreeCAD as A
import Part
from gear_direction import measure

class MeasuredFlank(unittest.TestCase):
    def test_planar_cad_normals_all_signs_and_nondefault_angles(self):
        for deg in (14.5,20,32):
            for sign in (-1,1):
                for radial in (-1,1):
                    a=math.radians(deg);normal=A.Vector(radial*math.sin(a),sign*math.cos(a),0)
                    face=Part.makePlane(2,2,A.Vector(10,0,0),normal)
                    shape=Part.makeCompound([face]);point=list(face.CenterOfMass)
                    angle,proof=measure(shape,dict(axis_xy_mm=[0,0],radii_mm=[5,15],axial_range_mm=[-5,5]),point,[1,0,0],[0,1,0],sign,radial)
                    self.assertAlmostEqual(angle,a);self.assertEqual(proof['faces'],[1])
    def test_no_compressive_patch_is_unresolved(self):
        face=Part.makePlane(2,2,A.Vector(10,0,0),A.Vector(.6,-.8,0))
        with self.assertRaises(ValueError):measure(Part.makeCompound([face]),dict(axis_xy_mm=[0,0],radii_mm=[5,15],axial_range_mm=[-5,5]),list(face.CenterOfMass),[1,0,0],[0,1,0],1,1)
    def test_outside_pitch_band_is_unresolved(self):
        face=Part.makePlane(2,2,A.Vector(10,0,0),A.Vector(.6,.8,0))
        with self.assertRaises(ValueError):measure(Part.makeCompound([face]),dict(axis_xy_mm=[0,0],radii_mm=[50,60],axial_range_mm=[-5,5]),list(face.CenterOfMass),[1,0,0],[0,1,0],1,1)

if __name__=='__main__':unittest.main()
