"""Read-only CAD reference admission, before accepted submission or FEM.

Invalid references are submission errors. Kernel crashes/time limits propagate as
infrastructure errors; they are never converted to designer failures.
"""
import sys
from pathlib import Path
from common import read,write,sha
from cad import objects,surface
from nominal_interfaces import measure
from reference_contract import errors as syntax_errors,face_pair

def check(man,doc,fits,shapes):
    errors=syntax_errors(man,doc,fits);checked=[]
    def face(ref):
        owner,n=ref.rsplit(':Face',1);n=int(n)
        if n<1 or owner not in shapes or n>len(shapes[owner].Faces):raise ValueError('Face does not exist: '+ref)
        f=shapes[owner].Faces[n-1]
        return f,surface(f,n)
    for ref in man.get('fixture_face_ids',[]):
        try:
            f,m=face(ref)
            if m['type']!='Plane' or m['area_mm2']<=1:
                raise ValueError('external mount must be planar with area >1 mm2')
            checked.append(dict(kind='mount',faces=[ref]))
        except (ValueError,KeyError,IndexError) as e:errors.append(ref+': '+str(e))
    for r in fits.get('records',[]):
        try:
            refs=face_pair(r);a=r['hole_occurrence'];b=r['shaft_occurrence']
            af,am=face(a+':Face'+str(refs[a]));bf,bm=face(b+':Face'+str(refs[b]))
            if am['type']!='Cylinder' or bm['type']!='Cylinder' or am['orientation']!='Reversed' or bm['orientation']!='Forward':
                raise ValueError('exact hole/shaft faces must be inward/outward cylinders')
            # Engagement establishes the referenced seat; clearance is scored by FIT.
            from cylindrical_seats import pair_frame
            from cylinder_engagement import measure as engagement
            frame=pair_frame(am,bm,tolerance=1e-4) or engagement(af,bf,am,bm)
            if not frame or frame['length_mm']<=1e-4:raise ValueError('exact face pair has no positive coaxial axial engagement')
            checked.append(dict(kind='fit',id=r.get('id',r.get('interface_id')),faces=r['face_ids'],length_mm=frame['length_mm']))
        except (ValueError,KeyError,IndexError) as e:errors.append('fit '+str(r.get('id',r.get('interface_id')))+': '+str(e))
    for c in doc.get('connections',[]):
        # Gear flanks and rolling internals have separate measured adapters.
        if c['mechanism'] in ['gear_mesh','rolling_bearing','supplied_motor']:continue
        # Internal proxy bodies are excluded by the measured bearing adapter in FEM.
        if not c.get('mating_faces'):
            errors.append('connection '+c['id']+': finite mating_faces required');continue
        for pair in c['mating_faces']:
            try:
                if len(pair)!=2 or {r.rsplit(':Face',1)[0] for r in pair}!={c['a'],c['b']}:raise ValueError('pair must name both endpoint owners')
                af,am=face(pair[0]);bf,bm=face(pair[1]);cert=measure(af,bf,am,bm)
                checked.append(dict(kind='connection',id=c['id'],faces=pair,measurement=cert))
            except (ValueError,KeyError,IndexError) as e:errors.append('connection '+c['id']+' '+str(pair)+': '+str(e))
    return dict(format_valid=not errors,errors=list(dict.fromkeys(errors)),checked=checked,
                engineering_verdict=None,contract='exact-geometry-references-v19',
                scope='Reference admissibility only; no strength, retention or assembly PASS')

def execute(source,output):
    source=Path(source)
    result=check(read(source/'design_manifest.json'),read(source/'structural_interfaces.json'),read(source/'fit_table.json'),objects(source/'assembly.step'))
    result['assembly_step_sha256']=sha(source/'assembly.step');write(output,result)
    return result

if __name__=='__main__':execute(*sys.argv[1:])
