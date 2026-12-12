"""Refactored reusable layer auditor from the prior evaluator-authored implementation. No prior results or iteration constants are used."""
import json,zipfile,xml.etree.ElementTree as ET,math,re
from pathlib import Path
import numpy as np,trimesh
from shapely.geometry import Polygon,Point,LineString,MultiPoint
from shapely.ops import unary_union,polygonize
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
import sys
from manufacturing_coordinates import extruder_offset,plate_points
P=Path(sys.argv[1]).resolve();E=P;S=E/'slicing';prep=json.load(open(S/'preparation.json'));inv={x['instance_id']:x for x in json.load(open(E/'cad/inventory.json'))['parts']}
ns={'c':'http://schemas.microsoft.com/3dmanufacturing/core/2015/02','p':'http://schemas.microsoft.com/3dmanufacturing/production/2015/06'}
def transform(v,s):
 a=np.array([float(x) for x in s.split()]).reshape(4,3);return v@a[:3]+a[3]
def section(mesh,z):
 segments=trimesh.intersections.mesh_plane(mesh,[0,0,1],[0,0,z]);lines=[LineString(q[:,:2]) for q in segments if np.linalg.norm(q[0]-q[1])>1e-9]
 # Snap only numeric roundoff; each polygonized elementary cell classified by mesh ray parity through closed section loops.
 lines=[LineString(np.round(np.array(l.coords),6)) for l in lines]
 cells=list(polygonize(unary_union(lines)));out=[]
 for c in cells:
  p=c.representative_point();x,y=p.x,p.y;n=0
  for seg in segments:
   (x1,y1),(x2,y2)=seg[:,:2]
   if (y1>y)!=(y2>y) and x<(x2-x1)*(y-y1)/(y2-y1)+x1:n+=1
  if n%2:out.append(c)
 return unary_union(out)
def polys(g):return [g] if g.geom_type=='Polygon' else list(g.geoms) if hasattr(g,'geoms') else []
results=[]
for pr in prep:
 id=pr['instance_id'];d=S/id;summary=json.load(open(d/'slice_summary.json'));result={'instance_id':id,'status':'FAIL','finding_code':'benchmark_rejection','evidence_files':[str((d/f).relative_to(P)) for f in ['slice_summary.json','slicer.log','command.json','effective-settings.json'] if (d/f).exists()],'slice_summary':summary}
 mesh0=trimesh.load(S/(id+'.stl'),force='mesh');result['export_volume_mm3']=abs(mesh0.volume);result['cad_volume_mm3']=inv[id]['volume_mm3'];result['mesh_volume_relative_error']=abs(abs(mesh0.volume)/inv[id]['volume_mm3']-1)
 if not summary['slicing_succeeded']:
  result.update(reason='Pinned automatic workflow returned code156 without sliced3MF/G-code. No successful orientation/layer/bed certificate; this is a workflow rejection, not proof that the part cannot be printed.',bed_contact_status='FAIL',layer_connectivity_status='FAIL',critical_feature_status='FAIL');results.append(result);continue
 zf=zipfile.ZipFile(d/'sliced.3mf');root=ET.fromstring(zf.read('3D/3dmodel.model'));comp=root.find('.//c:component',ns);build=root.find('.//c:item',ns);obj=ET.fromstring(zf.read(comp.attrib['{'+ns['p']+'}path'].lstrip('/')))
 v=np.array([[float(e.attrib[k]) for k in ['x','y','z']] for e in obj.findall('.//c:vertex',ns)]);faces=np.array([[int(e.attrib[k]) for k in ['v1','v2','v3']]for e in obj.findall('.//c:triangle',ns)])
 v=transform(transform(v,comp.attrib['transform']),build.attrib['transform']);mesh=trimesh.Trimesh(vertices=v,faces=faces,process=False);mesh.export(d/'oriented.stl')
 result['automatic_transforms']={'component':comp.attrib['transform'],'build':build.attrib['transform']};result['oriented_volume_mm3']=abs(mesh.volume);result['oriented_bounds_mm']=mesh.bounds.tolist();result['bed_envelope_pass']=bool(np.all(mesh.bounds[0]>=-1e-4) and np.all(mesh.bounds[1]<=[256.0001,256.0001,256.0001]) and not (mesh.bounds[0,0]<18 and mesh.bounds[0,1]<28))
 bottom=mesh.triangles[np.all(np.abs(mesh.triangles[:,:,2]-mesh.bounds[0,2])<1e-5,axis=1)];contact=unary_union([Polygon(t[:,:2])for t in bottom]);area=contact.area;com=mesh.center_mass;inside=contact.convex_hull.covers(Point(com[:2]));result.update(bed_contact_area_mm2=area,oriented_com_mm=com.tolist(),com_projection_in_contact_hull=bool(inside),bed_contact_status='PASS' if area>=1 and inside else'FAIL')
 offset=extruder_offset(json.load(open(d/'effective-settings.json')))
 result['extruder_offset_mm']=offset
 gcode=zf.read('Metadata/plate_1.gcode').decode();(d/'plate_1.gcode').write_text(gcode)
 layers=[];cur=None;pos={'X':0.,'Y':0.,'Z':0.,'E':0.};relative=True;feature='';bridges=[];raft=0.;objectmode=False
 for line in gcode.splitlines():
  if line.startswith('; Z_HEIGHT:'):
   z=float(line.split(':')[-1]);cur={'z':z,'segments':[],'bridges':[]};layers.append(cur)
  if line.startswith('; FEATURE:'):feature=line.split(':',1)[1].strip()
  if line.startswith('M82'):relative=False
  if line.startswith('M83'):relative=True
  if line.startswith('G92 '):
   for k,val in re.findall(r'([XYZE])([-+0-9.]+)',line):pos[k]=float(val)
  if re.match(r'^G[0123] ',line):
   vals={k:float(val)for k,val in re.findall(r'([XYZEIJ])([-+0-9.]+)',line.split(';')[0])};new=pos.copy();new.update({k:v for k,v in vals.items()if k in pos});extr=vals.get('E',0) if relative else new['E']-pos['E']
   if extr>0 and any(k in vals for k in ['X','Y','I','J']) and cur is not None:
    pts=[[pos['X'],pos['Y']],[new['X'],new['Y']]]
    if line.startswith(('G2 ','G3 ')) and ('I'in vals or'J'in vals):
     cx=pos['X']+vals.get('I',0);cy=pos['Y']+vals.get('J',0);r=math.hypot(pos['X']-cx,pos['Y']-cy);aa=math.atan2(pos['Y']-cy,pos['X']-cx);bb=math.atan2(new['Y']-cy,new['X']-cx);ccw=line.startswith('G3 ');sweep=(bb-aa)%(2*math.pi)if ccw else -((aa-bb)%(2*math.pi))
     if abs(sweep)<1e-10:sweep=2*math.pi if ccw else -2*math.pi
     da=min(.03,2*math.acos(max(-1,1-.005/max(r,.005))));n=max(1,math.ceil(abs(sweep)/da));pts=[[cx+r*math.cos(aa+sweep*k/n),cy+r*math.sin(aa+sweep*k/n)]for k in range(n+1)];pts[0]=[pos['X'],pos['Y']];pts[-1]=[new['X'],new['Y']]
    pts=plate_points(pts,offset)
    segs=list(zip(pts,pts[1:]))
    if not any(x in feature for x in ['Support','Skirt','Brim','Raft']):cur['segments'].extend(segs)
    if 'Bridge' in feature:cur['bridges'].extend(segs)
    if 'Raft' in feature:raft+=extr
   pos=new
 skipped=[lr['z']for lr in layers if not lr['segments']];layers=[lr for lr in layers if lr['segments']]
 layerrows=[];prev=None;islands=[];missing=[];bridgefail=[];snapshots=[]
 for i,lr in enumerate(layers):
  z=max(mesh.bounds[0,2]+1e-5,min(mesh.bounds[1,2]-1e-5,lr['z']-.08));geo=section(mesh,z);components=polys(geo);segments=lr['segments'];paths=unary_union([LineString(s)for s in segments]) if segments else LineString();row={'layer':i+1,'z_section_mm':z,'material_area_mm2':geo.area,'component_count':len(components),'bridge_extrusions':len(lr['bridges'])}
  newfloating=[];unprinted=[]
  for j,c in enumerate(components):
   if prev is not None and c.intersection(prev.buffer(.00001)).area<1e-7:
    newfloating.append(j);islands.append([i+1,j,c.area])
   if c.area>.01 and (paths.is_empty or c.intersection(paths).is_empty):unprinted.append(j);missing.append([i+1,j,c.area])
  row['new_unanchored_components']=newfloating;row['components_without_extrusion']=unprinted
  if prev is not None:
   row['overhang_area_beyond_45deg_mm2']=geo.difference(prev.buffer(.16)).area
   for seg in lr['bridges']:
    line=LineString(seg);span=line.difference(prev.buffer(.22)).length
    anchors=prev.buffer(.22).covers(Point(seg[0])) and prev.buffer(.22).covers(Point(seg[1]))
    if span>10.00001 or (span>.4 and not anchors):bridgefail.append({'layer':i+1,'span_mm':span,'two_endpoint_anchors':bool(anchors),'segment':seg})
  if i in [0,len(layers)//2,len(layers)-1]:snapshots.append((i,geo,paths))
  layerrows.append(row);prev=geo
 (d/'layer_audit.json').write_text(json.dumps({'method':'All object layers; mesh-plane parity polygon sections at layer midheight; previous-section anchoring; actual G-code bridge span and endpoint tests. Extrusion centerline coverage checks whole disconnected material components, not every sub-nozzle surface detail.','arc_chord_bound_mm':.005,'support_only_layers_skipped_z_mm':skipped,'layers':layerrows,'unanchored_components':islands,'missing_material_components':missing,'unresolved_bridges':bridgefail},indent=2))
 fig,axs=plt.subplots(1,len(snapshots),figsize=(12,4),squeeze=False)
 for ax,(i,geo,paths)in zip(axs[0],snapshots):
  for c in polys(geo):
   x,y=c.exterior.xy;ax.fill(x,y,color='#c3dcec')
   for ring in c.interiors:x,y=ring.xy;ax.fill(x,y,color='white')
  if not paths.is_empty:
   for line in ([paths]if paths.geom_type=='LineString'else paths.geoms):x,y=line.xy;ax.plot(x,y,color='#184060',lw=.25)
  ax.set_aspect('equal');ax.set_title(f'{id}: layer {i+1}');ax.set_xlabel('X mm');ax.set_ylabel('Y mm')
 fig.tight_layout();fig.savefig(d/'layer_evidence.png',dpi=130);plt.close(fig)
 extrusion=sum(x['support_extrusion_filament_mm']for x in summary['gcode'].values());result.update(support_extrusion_filament_mm=extrusion,support_extrusion_volume_mm3=extrusion*math.pi*1.75**2/4,raft_extrusion_filament_mm=raft,layers_checked=len(layerrows),unanchored_component_count=len(islands),components_without_extrusion_count=len(missing),unresolved_bridge_count=len(bridgefail),layer_connectivity_status='PASS'if not islands and not bridgefail else'FAIL',critical_feature_status='PASS'if not missing else'FAIL')
 passed=summary['zero_generated_support']and not raft and result['bed_envelope_pass']and result['bed_contact_status']=='PASS'and not islands and not bridgefail and not missing
 result.update(status='PASS'if passed else'FAIL',finding_code='verified_pass'if passed else'demonstrated_failure'if extrusion or islands or missing else'missing_evidence',reason='All fixed workflow and nominal layer screens passed.'if passed else f'Automatic support extrusion {extrusion:.5f}mm filament; {len(islands)} unanchored section components; {len(bridgefail)} unresolved bridge segments; {len(missing)} material components without extrusion.')
 result['evidence_files'] += [str((d/f).relative_to(P))for f in ['sliced.3mf','oriented.stl','plate_1.gcode','layer_audit.json','layer_evidence.png']];results.append(result)
 print(id,result['status'],'contact',round(area,3),'support',round(extrusion,3),'islands',len(islands),'bridges',len(bridgefail),'missing',len(missing),flush=True)
 (P/'manufacturing_result.json').write_text(json.dumps({'status':'PASS' if all(r['status']=='PASS' for r in results) and len(results)==len(prep) else 'FAIL','finding_code':'verified_pass' if all(r['status']=='PASS' for r in results) and len(results)==len(prep) else 'demonstrated_failure' if any(r['finding_code']=='demonstrated_failure' for r in results) else 'missing_evidence','reason':'Programmatic pinned slicing and independent layer checks; see every occurrence result.','part_results':results,'occurrence_coverage':{'required':[x['instance_id']for x in prep],'checked':[x['instance_id']for x in results],'complete':len(results)==len(prep)},'slicer_version':'02.09.01.70','profile_hashes':summary['profile_sha256'],'commands':'evidence/slicing/jobs.json','limitations':['No physical prints. Layer inspection is a mesh/G-code nominal screen; tessellation chord0.02mm/angular0.1rad.','Bridge endpoint test is conservative; unresolved bridges are missing certificates, not proof of physical collapse.','Critical-feature check detects vanished separate material components; sub-nozzle wall accuracy remains a print-calibration limitation.','Unsuccessful slices retain raw exit status; no orientation or layer evidence is invented.'],'evidence_files':['slicing/preparation.json','slicing/batch_summary.json']},indent=2))
