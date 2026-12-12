import copy
import tempfile
import unittest
from pathlib import Path

import numpy as np
import FreeCAD as A
import Part
from cad import objects
from cad_predicates import measured_seat
from seat_frame import reconcile
from bearing_support import evaluate, EPS
from test_bearing_support import build


class SeatFrameTests(unittest.TestCase):
 def test_rounded_metadata_preserves_exact_network_and_input(self):
  with tempfile.TemporaryDirectory() as tmp:
   docs=build(Path(tmp)/'input');sh=objects(Path(tmp)/'input/assembly.step')
   before=evaluate(dict(shapes=sh,documents=docs),dict(support=docs['rotational_support.json']))
   self.assertEqual(before['verdict'],'YES')
   old=copy.deepcopy(docs)
   for c in docs['structural_interfaces.json']['connections']:
    if c['mechanism']=='interference_fit':c['frame']['origin_mm'][1]+=0.00004273188
   declared=copy.deepcopy(docs)
   after=evaluate(dict(shapes=sh,documents=docs),dict(support=docs['rotational_support.json']))
   records=after['evidence'].pop('frame_reconciliations')
   self.assertGreater(len(records),0);self.assertEqual(after,before);self.assertEqual(docs,declared)
   self.assertTrue(all(r['declared_axis_offset_mm']>EPS and not r['geometry_changed'] and not r['granted_additional_constraints'] for r in records))
   self.assertNotEqual(old,docs)

 def pair(self, offset=0, gap=0, z=0):
  a=Part.makeCylinder(2,4).cut(Part.makeCylinder(1.5,4))
  b=Part.makeCylinder(1.5-gap,4,A.Vector(offset,0,z))
  af=next(f for f in a.Faces if type(f.Surface).__name__=='Cylinder' and f.Orientation=='Reversed')
  bf=next(f for f in b.Faces if type(f.Surface).__name__=='Cylinder')
  return af,bf

 def connection(self):
  return dict(id='seat',a='a',b='b',mechanism='interference_fit',mating_faces=[['a:Face1','b:Face1']],frame=dict(origin_mm=[0,.00004273188,0],axis=[0,0,1]))

 def test_real_noncoaxial_geometry_is_still_no(self):
  m,error=measured_seat(*self.pair(offset=.001),'bearing_support')
  self.assertIsNone(m);self.assertEqual(error['verdict'],'NO')

 def test_no_axial_engagement_is_still_no(self):
  m,error=measured_seat(*self.pair(z=5),'bearing_support')
  self.assertIsNone(m);self.assertEqual(error['verdict'],'NO')

 def test_loose_actual_seat_unchanged_no(self):
  with tempfile.TemporaryDirectory() as tmp:
   docs=build(Path(tmp)/'input','loose_seat');sh=objects(Path(tmp)/'input/assembly.step')
   result=evaluate(dict(shapes=sh,documents=docs),dict(support=docs['rotational_support.json']))
   self.assertEqual(result['verdict'],'NO');self.assertIn('Radially loose',result['evidence']['reason'])

 def test_wrong_axis_and_wrong_face_identity_reject(self):
  m,error=measured_seat(*self.pair(),'bearing_support');self.assertIsNone(error)
  c=self.connection();c['frame']['axis']=[1,0,0]
  with self.assertRaisesRegex(ValueError,'direction'):reconcile(c,c['mating_faces'][0],m,EPS)
  c=self.connection();c['b']='wrong'
  with self.assertRaisesRegex(ValueError,'endpoints'):reconcile(c,c['mating_faces'][0],m,EPS)
  c=self.connection()
  with self.assertRaisesRegex(ValueError,'explicit original'):reconcile(c,['a:Face2','b:Face2'],m,EPS)

 def test_no_nearest_feature_or_silent_metadata_edit(self):
  m,error=measured_seat(*self.pair(),'bearing_support');self.assertIsNone(error)
  c=self.connection();c['frame']['origin_mm']=[123,456,789];old=copy.deepcopy(c)
  r=reconcile(c,c['mating_faces'][0],m,EPS)
  self.assertEqual(c,old);self.assertEqual(r['measured_origin_mm'],m['axis_point_mm'])
  self.assertEqual(r['faces'],c['mating_faces'][0]);self.assertGreater(r['declared_axis_offset_mm'],400)

 def test_precise_metadata_has_no_new_receipt(self):
  m,error=measured_seat(*self.pair(),'bearing_support');self.assertIsNone(error)
  c=self.connection();c['frame']['origin_mm']=m['axis_point_mm']
  self.assertIsNone(reconcile(c,c['mating_faces'][0],m,EPS))

if __name__=='__main__':unittest.main()
