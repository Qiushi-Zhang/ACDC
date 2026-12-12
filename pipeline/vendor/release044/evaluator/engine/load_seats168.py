"""Prospective required-face seating policy, independently measured from CAD.

Only declared surface-contact seats and actual installed clamp contact faces
are governed here. Gear/bearing-internal/fitted-seat laws retain their explicit
models. No statement that a physical sharp edge cannot transmit force.
"""
import math
from cad_predicates import face

def inspect(shapes,si):
 pairs=[]
 for c in si['connections']:
  if c['mechanism']=='surface_contact':
   pairs.extend((c['id'],refs) for refs in c['mating_faces'])
 for stack in si.get('clamp_stacks',[]):pairs.extend((stack['id'],refs) for refs in stack['contact_faces'])
 rows=[]
 for identity,refs in pairs:
  a,af=face(shapes,refs[0]);b,bf=face(shapes,refs[1]);area=float(af.common(bf).Area)
  if not math.isfinite(area) or area<0:raise ArithmeticError('Invalid measured contact area')
  rows.append(dict(requirement=identity,faces=refs,instances=[a,b],common_area_mm2=area,
   verdict='YES' if area>1e-6 else 'NO',policy='required-finite-area-seat168',
   meaning='Declared load-support face requires actual positive area under the existing1e-6mm2 metric; an edge is not credited as a seated face'))
 return rows
