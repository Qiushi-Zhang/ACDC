"""Measured mating geometry, independent of endpoint material. Not retention proof."""
import sys
from pathlib import Path
import numpy as np
import FreeCAD as A
import Part
from common import read, write, sha
from cylindrical_seats import pair_frame

def surface_centroid(shape):
    """Area-weighted face centroid; FreeCAD compounds lack CenterOfMass."""
    faces = shape.Faces
    area = sum(face.Area for face in faces)
    if area <= 1e-5:
        raise ValueError('No positive surface area for contact centroid')
    center = A.Vector(0, 0, 0)
    for face in faces:
        center += face.CenterOfMass * (face.Area / area)
    return center

def measure(af, bf, am, bm):
    if am['type'] == bm['type'] == 'Cylinder':
        if {am['orientation'], bm['orientation']} != {'Forward', 'Reversed'}:
            raise ValueError('Cylinder pair does not identify exterior and receiving bore')
        hole, shaft = (am, bm) if am['orientation'] == 'Reversed' else (bm, am)
        frame = pair_frame(hole, shaft, tolerance=1e-4)
        if frame is None:
            from cylinder_engagement import measure as measure_engagement
            hf,sf=(af,bf) if am['orientation']=='Reversed' else (bf,af)
            frame=measure_engagement(hf,sf,hole,shaft)
        if frame is None: raise ValueError('No coaxial full-circumference overlapping engagement')
        clearance = 2 * (hole['Radius'] - shaft['Radius'])
        if abs(clearance) > .16: raise ValueError('Diametral mismatch exceeds nominal interface limit 0.16 mm')
        return dict(kind='cylindrical_seat', **frame, diametral_clearance_mm=clearance,
                    area_mm2=2*np.pi*min(hole['Radius'], shaft['Radius'])*frame['length_mm'],
                    geometric_constraints=['tx','ty','rx','ry'], axial_or_torque_retention_proven=False)
    if am['type'] == bm['type'] == 'Cone':
        intersection=af.common(bf)
        if intersection.Area<=1e-5 or not intersection.Faces:raise ValueError('No positive common conical contact area')
        face=intersection.Faces[0];u0,u1,v0,v1=face.ParameterRange;point=face.valueAt((u0+u1)/2,(v0+v1)/2)
        an=af.normalAt(*af.Surface.parameter(point));bn=bf.normalAt(*bf.Surface.parameter(point))
        if an.dot(bn)>-1+1e-7:raise ValueError('Conical contact normals are not opposed')
        return dict(kind='conical_seat',area_mm2=intersection.Area,center_mm=list(point),
                    geometric_constraints=['unilateral_conical_contact'],axial_or_torque_retention_proven=False)
    if am['type'] == bm['type'] == 'Plane':
        an = af.normalAt(*af.Surface.parameter(af.CenterOfMass)); bn = bf.normalAt(*bf.Surface.parameter(bf.CenterOfMass))
        if an.dot(bn) > -1+1e-7: raise ValueError('Planar mating normals are not opposed')
        signed = (bf.CenterOfMass-af.CenterOfMass).dot(an)
        if abs(signed) > .05: raise ValueError('Planar separation exceeds nominal seating limit 0.05 mm')
        projected = bf.copy(); projected.translate(an*-signed); intersection = af.common(projected)
        if intersection.Area <= 1e-5: raise ValueError('No positive projected overlap area')
        return dict(kind='planar_seat', area_mm2=intersection.Area, gap_mm=signed,
                    normal_from_a=list(an), center_mm=list(surface_centroid(intersection)),
                    geometric_constraints=['one_sided_normal_contact'], axial_or_torque_retention_proven=False)
    raise ValueError('Unsupported mating surface pair: '+am['type']+'/'+bm['type'])

def audit(source, run, output):
    source, run = Path(source), Path(run); doc = read(source/'structural_interfaces.json')
    if doc['assembly_step_sha256'] != sha(source/'assembly.step'): raise ValueError('Final STEP hash mismatch')
    inventory = {p['instance_id']:p for p in read(run/'cad/inventory.json')['parts']}; shapes = {}
    def shape(identity):
        if identity not in shapes:
            s=Part.Shape(); s.read(str(run/'cad/parts'/(identity+'.brep'))); shapes[identity]=s
        return shapes[identity]
    rows=[]
    for c in doc['connections']:
        row={k:c.get(k) for k in ['id','a','b','type','mechanism','free_dofs','frame','hardware']}
        row.update(patches=[], missing_evidence=[])
        for pair in c.get('mating_faces',[]):
            try:
                refs={ref.rsplit(':Face',1)[0]:int(ref.rsplit(':Face',1)[1]) for ref in pair}; a,b=c['a'],c['b']
                if set(refs)!={a,b}: raise ValueError('Face owners differ from connection endpoints')
                ai,bi=refs[a],refs[b]
                am=next(f for f in inventory[a]['faces'] if f['face']==ai); bm=next(f for f in inventory[b]['faces'] if f['face']==bi)
                cert=measure(shape(a).Faces[ai-1],shape(b).Faces[bi-1],am,bm)
                row['patches'].append(dict(cert,faces={a:ai,b:bi},face_references=pair))
            except (ValueError,KeyError,IndexError,StopIteration) as exc:
                row['missing_evidence'].append(dict(reason=str(exc),interface_id=c['id'],faces=pair))
        row['geometry_verified']=bool(row['patches']) and not row['missing_evidence']
        row['scope']='Mating geometry only; fixed labels do not certify attachment or physical capacity'
        rows.append(row)
    result=dict(method='measured-nominal-interface-pairs-v2',assembly_step_sha256=doc['assembly_step_sha256'],connections=rows)
    write(output,result); return result

if __name__=='__main__': audit(*map(Path,sys.argv[1:]))
