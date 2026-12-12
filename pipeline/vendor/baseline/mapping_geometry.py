"""Actual-face connectedness and support-interface checks for model proposals."""
import sys,math
from pathlib import Path
import FreeCAD as A, Part
from common import read,write
from cad import common_bbox

def audit(run,mapping_file,out):
    parts={p['instance_id']:p for p in read(run/'cad/inventory.json')['parts']};man=read(Path(read(run/'provenance.json')['source'])/'design_manifest.json');materials={r['instance_id']:r['material']for r in man['instances']};meta={r['instance_id']:r for r in man['instances']};shapes={}
    def shape(id):
        if id not in shapes:s=Part.Shape();s.read(str(run/'cad/parts'/f'{id}.brep'));shapes[id]=s
        return shapes[id]
    mapping=read(mapping_file);rows=[];errors=[]
    for c in mapping['cases']:
        id=c['part_id'];s=shape(id);row={'part_id':id,'supports':[],'loads':[]}
        for idx in c['fixed_faces']:
            f=s.Faces[idx-1];matches=[]
            for other,p in parts.items():
                if other==id or materials[other]=='PLA':continue
                bb=p['bbox_mm'];fb=f.BoundBox
                if any([fb.XMin,fb.YMin,fb.ZMin][k]>bb[1][k]+.1 or [fb.XMax,fb.YMax,fb.ZMax][k]<bb[0][k]-.1 for k in range(3)):continue
                distance=f.distToShape(shape(other))[0]
                if distance<=.1:matches.append({'part_id':other,'distance_mm':distance})
            if not matches and type(f.Surface).__name__=='Cylinder':
                fc=parts[id]['faces'][idx-1]
                for other,p in parts.items():
                    if 'FASTENER'not in meta[other].get('roles',[]):continue
                    for hc in p['faces']:
                        if hc['type']!='Cylinder' or hc['orientation']!='Forward':continue
                        axial=min(fc['bbox_mm'][1][2],hc['bbox_mm'][1][2])-max(fc['bbox_mm'][0][2],hc['bbox_mm'][0][2])
                        if abs(fc['Axis'][2])>.999 and abs(hc['Axis'][2])>.999 and math.dist(fc['Center'][:2],hc['Center'][:2])<1e-6 and axial>0 and hc['Radius']<fc['Radius']:
                            matches.append({'part_id':other,'nominal_bolt_interface':True,'radial_clearance_mm':fc['Radius']-hc['Radius'],'axial_overlap_mm':axial,'assumption':'Ideal rigid purchased fastener transfer at actual coaxial intended attachment hole, per fixed component surrogate; not proof of physical friction/contact or retention'})
            row['supports'].append({'face':idx,'mating_hardware':matches})
            if not matches:errors.append(id+': fixed face has no actual adjacent hardware '+str(idx))
        for l in c['loads']:
            ids=l['faces'];faces=[s.Faces[i-1]for i in ids];record={'faces':ids}
            if 'stage'in l['interface_role']:
                if any(type(f.Surface).__name__!='Plane' or abs(f.Surface.Axis.z)>.001 for f in faces):errors.append(id+': gear patch is not vertical flank facets')
                reach={0};todo=[0]
                while todo:
                    j=todo.pop()
                    for k in set(range(len(faces)))-reach:
                        if faces[j].distToShape(faces[k])[0]<1e-6:reach.add(k);todo.append(k)
                record['connected_flank']=len(reach)==len(faces)
                if not record['connected_flank']:errors.append(id+': gear patch disconnected')
                fvec=A.Vector(*l['force_N']);dots=[]
                for f in faces:
                    u0,u1,v0,v1=f.ParameterRange;n=f.normalAt((u0+u1)/2,(v0+v1)/2);dots.append(n.dot(fvec))
                record['normal_force_dots']=dots
                if any(x>=0 for x in dots):errors.append(id+': load does not push into chosen flank')
            row['loads'].append(record)
        rows.append(row)
    write(out,{'valid':not errors,'errors':errors,'components':rows,'limits':'Nominal actual-interface and connected compressive-flank validation; not nonlinear contact equilibrium'})
    if errors:raise ValueError('; '.join(errors))
if __name__=='__main__':audit(*map(Path,sys.argv[1:]))
