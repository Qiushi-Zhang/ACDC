import unittest,sys,math
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'fem'))
from gear_direction import angle_from_normals

class GearDirection(unittest.TestCase):
    def test_all_load_and_mesh_signs(self):
        for sign in (-1,1):
            for radial in (-1,1):
                for angle in (14.5,20,25,35):
                    a=math.radians(angle);n=[radial*math.sin(a),sign*math.cos(a),0]
                    self.assertAlmostEqual(angle_from_normals([n],[1,0,0],[0,1,0],sign,radial),a)
    def test_rotated_frame(self):
        for az in (.3,1.9,3.5):
            er=np.array([math.cos(az),math.sin(az),0]);et=np.array([-er[1],er[0],0]);a=.4
            self.assertAlmostEqual(angle_from_normals([er*math.sin(a)+et*math.cos(a)],er,et,1,1),a)
    def test_inconsistent_normals(self):
        with self.assertRaisesRegex(ValueError,'one measured normal'):
            angle_from_normals([[.6,.8,0],[.8,.6,0]],[1,0,0],[0,1,0],1,1)
    def test_wrong_compressive_sign(self):
        with self.assertRaisesRegex(ValueError,'compressive'):
            angle_from_normals([[.6,-.8,0]],[1,0,0],[0,1,0],1,1)
    def test_nonplanar_or_nonunit(self):
        for n in ([[.5,.5,.70710678]],[[.5,.5,0]]):
            with self.assertRaises(ValueError):angle_from_normals(n,[1,0,0],[0,1,0],1,1)
    def test_empty_nonfinite_or_wrong_shape(self):
        for n in ([],[[float('nan'),1,0]],[[1,0]]):
            with self.assertRaises(ValueError):angle_from_normals(n,[1,0,0],[0,1,0],1,1)
    def test_bad_pitch_frame_or_sign(self):
        for er,et,sign,radial in [([2,0,0],[0,1,0],1,1),([1,0,0],[1,0,0],1,1),([1,0,0],[0,0,1],1,1),([1,0,0],[0,1,0],0,1)]:
            with self.assertRaises(ValueError):angle_from_normals([[.6,.8,0]],er,et,sign,radial)
    def test_zero_pressure_angle_not_defaulted(self):
        with self.assertRaises(ValueError):angle_from_normals([[0,1,0]],[1,0,0],[0,1,0],1,1)

if __name__=='__main__':unittest.main()
