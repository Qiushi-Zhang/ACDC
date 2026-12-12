"""Compile existing hash-bound mating faces to measured nominal cylinder patches.

No extra designer simulation file. Only complete axial cylinders are supported
here; trimmed/partial surfaces need their own adapter, never their bounding box.
The returned extents come from both actual faces, not a submitted interval.
"""
import math
from common import read,sha

def load(source,inventory):
    file=source/'structural_interfaces.json'
    if not file.exists():return None
    doc=read(file)
    if doc.get('assembly_step_sha256')!=sha(source/'assembly.step'):
        raise ValueError('Mating face metadata does not match final STEP hash')
    parts={p['instance_id']:p for p in inventory['parts']};pairs={}
    for c in doc['connections']:
        for pair in c['mating_faces']:
            bound=[]
            for ref in pair:
                owner,index=ref.rsplit(':Face',1);index=int(index)
                if owner not in parts:raise ValueError('Unknown mating face owner '+owner)
                faces=[f for f in parts[owner]['faces'] if f['face']==index]
                if len(faces)!=1:raise ValueError('Unknown mating face '+ref)
                bound.append((owner,faces[0]))
            if {p[0] for p in bound}!={c['a'],c['b']}:raise ValueError('Mating faces do not belong to connection endpoints')
            key=tuple(sorted(pair));pairs.setdefault(key,dict(connection=c['id'],faces=bound,references=list(pair)))
    return list(pairs.values())

def measure(receiver,hardware):
    if receiver['type']!='Cylinder' or hardware['type']!='Cylinder':return None
    if receiver['orientation']!='Reversed' or hardware['orientation']!='Forward':return None
    if any(abs(f['Axis'][2])<.999999 for f in [receiver,hardware]):return None
    if math.dist(receiver['Center'][:2],hardware['Center'][:2])>1e-4:return None
    if abs(receiver['Radius']-hardware['Radius'])>=.08:return None
    for face in [receiver,hardware]:
        length=face['bbox_mm'][1][2]-face['bbox_mm'][0][2]
        expected=2*math.pi*face['Radius']*length
        if length<=0 or not math.isclose(face.get('angular_span_rad',0),2*math.pi,abs_tol=1e-7):return None
        if not math.isclose(face['area_mm2'],expected,rel_tol=1e-7,abs_tol=1e-7):return None
    lo=max(f['bbox_mm'][0][2] for f in [receiver,hardware]);hi=min(f['bbox_mm'][1][2] for f in [receiver,hardware])
    return [lo,hi] if hi>lo else None

def contacts(rows,receiver,parts,materials):
    result=[]
    for row in rows:
        for (owner,face),(other,mate) in [row['faces'],row['faces'][::-1]]:
            if owner!=receiver or materials[other]=='PLA':continue
            extent=measure(face,mate)
            if extent is not None:
                result.append(dict(face=face,hardware=other,hardware_face=mate['face'],range_mm=extent,
                                   connection=row['connection'],face_references=row['references']))
    return result
