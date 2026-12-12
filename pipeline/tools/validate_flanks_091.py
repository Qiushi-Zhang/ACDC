import sys,math,json,unittest
from pathlib import Path
import numpy as np
import FreeCAD as A,Part
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'vendor/release044/evaluator/fem'))
from gear_direction import measure
# Existing planar caller tests exercise all signs and non-default angles.
import importlib.util
spec=importlib.util.spec_from_file_location('old_flank_tests',P/'vendor/release044/evaluator/tests/test_gear_direction_cad_5.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(mod));assert r.wasSuccessful()
a=A.Vector(10,0,-1);b=A.Vector(11,-.3,-1);c=A.Vector(9,.5,-1);z=A.Vector(0,0,2)
f1=Part.Face(Part.makePolygon([a,a+z,b+z,b,a]));f2=Part.Face(Part.makePolygon([a,c,c+z,a+z,a]));shape=Part.makeCompound([f1,f2]);band=dict(axis_xy_mm=[0,0],radii_mm=[5,15],axial_range_mm=[-1,1])
angle,proof=measure(shape,band,list(f1.CenterOfMass),[1,0,0],[0,1,0],1,1);assert len(proof['faces'])==1 and len(proof['connected_patch_faces'])==2;assert abs(angle-math.atan(.3))<1e-10
try:measure(shape,band,[10,0,0],[1,0,0],[0,1,0],1,1)
except ValueError:pass
else:raise AssertionError('Ambiguous nearest corner accepted')
Path(sys.argv[1]).write_text(json.dumps({'existing_tests':r.testsRun,'new_cases':['unique_local_normal_on_faceted_patch','ambiguous_corner_rejected'],'fixture_angle_deg':math.degrees(angle)},indent=2));print('PASS faceted flank cases')
