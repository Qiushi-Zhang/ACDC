"""Run inside pinned FreeCAD. Read STEP, never execute submitted design code."""
import sys, json, hashlib, math
from pathlib import Path
from config import LEGACY, MATERIALS
sys.path.insert(0,str(LEGACY))
import FreeCAD as A
import Part
import numpy as np
from cad import objects, surface, volume_centroid, gear_measurements
from tooth_faces import choose
from native_export import native_export_batch

def dump(p,x): p.write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def signature(f):
    I=f.MatrixOfInertia
    return dict(area_mm2=f.Area,center_mm=list(f.CenterOfMass),
      inertia_com_mm4=[[getattr(I,'A%d%d'%(i,j)) for j in (1,2,3)] for i in (1,2,3)])

def extract(source,out,packet_path=None):
    out.mkdir(parents=True,exist_ok=True); (out/'parts').mkdir(exist_ok=True)
    from full_format import load_documents,verify_document_bindings
    docs=load_documents(source)
    packet=json.loads(packet_path.read_text()) if packet_path is not None else None
    step_hash=verify_document_bindings(source,docs,packet)
    validated_motor_pair=None;seated=[];declared_contacts=[];contact_states=[]
    if packet_path is not None:
        from full_format import adapt
        docs,validated_motor_pair=adapt(docs,json.loads(packet_path.read_text()))
    man=docs['design_manifest']; shapes=objects(source/'assembly.step')
    from seated_contacts import SUPPORTED,authorized,measure
    for c in docs['structural_interfaces']['connections']:
        if c['mechanism'] in SUPPORTED:
            if packet_path is None:raise ValueError('Retainer requires current-worker prerequisite packet')
            authorized(json.loads(packet_path.read_text()),c)
            seated.extend(measure(shapes,c))
    for c in docs['structural_interfaces']['connections']:
        if c['mechanism']!='surface_contact':continue
        measured=measure(shapes,c);declared_contacts.extend(measured)
        for refs in c['mating_faces']:
            fs=[shapes[n].Faces[int(i)-1] for n,i in [r.rsplit(':Face',1) for r in refs]]
            distance=float(fs[0].distToShape(fs[1])[0]);area=float(fs[0].common(fs[1]).Area)
            ids=[r['id'] for r in measured if {p['body']+':Face'+str(p['faces'][0]) for p in r['patches']}==set(refs)]
            if not ids and distance<=1e-5:raise ValueError('Zero-gap line/point contact has no finite FEM patch: '+c['id'])
            contact_states.append(dict(connection=c['id'],faces=refs,distance_mm=distance,area_mm2=area,status='SEATED' if ids else 'OPEN_NO_LOAD_TRANSFER',couplings=ids))
    meta={x['instance_id']:x for x in man['instances']}
    if set(meta)!=set(shapes): raise ValueError('STEP/manifest occurrence mismatch')
    native_breps=native_export_batch(shapes,source/'assembly.step',out/'parts')
    parts={}
    for name,shape in shapes.items():
        if meta[name]['material'] not in MATERIALS and name not in (validated_motor_pair or []): raise ValueError('Unsupported material '+name)
        # Keep translator side effects away from the measured shape/mesh handoff.
        brep=native_breps[name]
        (out/'parts'/(name+'.brep')).write_text(brep)
        faces=[]
        for i,f in enumerate(shape.Faces,1):
            d=surface(f,i); d['cad_face']=signature(f); faces.append(d)
        parts[name]=dict(material=meta[name]['material'],roles=meta[name]['roles'],
                         volume_mm3=shape.Volume,center_mm=list(volume_centroid(shape)),faces=faces,
                         brep_sha256=hashlib.sha256(brep.encode()).hexdigest())
    stages=[]
    for i,s in enumerate(man['stages']):
        stages.append(dict(stage=i+1,module_mm=s['module_mm'],sun=s['sun']['instance'],
          ring=s['ring']['instance'],carrier=s['carrier'],planets=s['planets']['instances'],
          teeth=dict(sun=s['sun']['teeth'],ring=s['ring']['teeth'],planet=s['planets']['teeth'])))
    measured=gear_measurements(dict(stages=stages),shapes,{})
    dump(out/'gear_measurements.json',measured)
    contacts={str(sign):[] for sign in (1,-1)};angle_audit=[]
    for s,meas,decl in zip(stages,measured,man['stages']):
        if meas['section_selection']['status']!='PASS': raise ValueError('No measured gear section')
        rows={r['instance_id']:r for r in meas['measurements']}
        for r in rows.values():
            if 'error' in r or r['teeth']!=s['teeth'][r['role']]: raise ValueError('Measured tooth count disagreement')
        m=s['module_mm']; rs=m*s['teeth']['sun']/2; rr=m*s['teeth']['ring']/2; rp=m*s['teeth']['planet']/2
        if s['teeth']['ring']!=s['teeth']['sun']+2*s['teeth']['planet']: raise ValueError('Tooth closure')
        declared_angle=decl.get('pressure_angle_deg')
        if declared_angle is not None and (isinstance(declared_angle,bool) or not math.isfinite(declared_angle) or not 0<declared_angle<90):raise ValueError('Invalid declared pressure angle')
        for planet in s['planets']:
            xy=np.array(rows[planet]['axis_xy_mm']); er=np.r_[xy/np.linalg.norm(xy),0]; et=np.array([-er[1],er[0],0])
            if abs(np.linalg.norm(xy)-(rs+rp))>.03: raise ValueError('Planet center distance')
            for kind,radius,radial_sign in [('sun',rs,1),('ring',rr,-1)]:
                gear=s[kind]; bands=[rows[n]['tooth_axial_range_mm'] for n in (gear,planet)]
                zr=[max(x[0] for x in bands),min(x[1] for x in bands)]
                if zr[1]<=zr[0]: raise ValueError('No axial gear overlap')
                point=np.r_[radius*er[:2],sum(zr)/2]
                for sign in (1,-1):
                    if declared_angle is None:
                        from gear_direction import contact_direction
                        band=dict(axis_xy_mm=[0,0],radii_mm=[radius-m/2,radius+m/2],axial_range_mm=zr)
                        normal,proof=contact_direction(shapes[gear],band,point,er,et,sign,radial_sign)
                        angle_audit.append(dict(stage=s['stage'],gear=gear,planet=planet,kind=kind,sign=sign,**proof))
                    else:
                        alpha=math.radians(declared_angle)
                        normal=sign*et*math.cos(alpha)+radial_sign*er*math.sin(alpha)
                    patches=[]
                    for name,axis,r,force in [(gear,[0,0],radius,-normal),(planet,xy.tolist(),rp,normal)]:
                        band=dict(axis_xy_mm=axis,radii_mm=[r-m/2,r+m/2],axial_range_mm=zr)
                        load=dict(radial_band=band,moment_center_mm=point.tolist(),force_N=force.tolist())
                        faces=choose(shapes[name],load)
                        patches.append(dict(body=name,faces=faces,radial_band=band))
                    contacts[str(sign)].append(dict(id='gear_%s_%s_%s'%(s['stage'],kind,planet),
                       a=gear,b=planet,point_mm=point.tolist(),normal=normal.tolist(),patches=patches))
    # Trim cylindrical interface patches to the actual shared axial interval.
    for conn in docs['structural_interfaces']['connections']:
        conn['patches']=[]
        for refs in conn['mating_faces']:
            fs=[]
            for ref in refs:
                name,num=ref.rsplit(':Face',1); num=int(num)
                fs.append((name,num,parts[name]['faces'][num-1]))
            cylinders=all(f['type']=='Cylinder' for _,_,f in fs)
            interval=None
            if cylinders:
                if any(abs(abs(f['Axis'][2])-1)>1e-8 for _,_,f in fs):raise ValueError('Only common-Z cylinder adapter available')
                interval=[max(f['bbox_mm'][0][2] for _,_,f in fs),min(f['bbox_mm'][1][2] for _,_,f in fs)]
                if interval[1]<=interval[0]: raise ValueError('No cylindrical overlap '+conn['id'])
            for name,num,f in fs:
                patch=dict(body=name,faces=[num])
                if interval: patch['axial_range_mm']=interval;patch['axis']=[0,0,1]
                conn['patches'].append(patch)
    dump(out/'extraction.json',dict(step_sha256=step_hash,documents=docs,parts=parts,gear_contacts=contacts,validated_motor_pair=validated_motor_pair,seated_retainer_contacts=seated,declared_surface_contacts=declared_contacts,declared_contact_states=contact_states,measured_pressure_angles=angle_audit))
    print('Extracted',len(parts),'solids,',len(contacts['1']),'gear contacts per sign',flush=True)

if __name__=='__main__': extract(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else None)
