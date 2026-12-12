"""Read-only support-toolpath diagnostics. Never determines or changes MF scores."""
import hashlib,json,math,re,time
from pathlib import Path
import numpy as np

NUMBER=r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,data):Path(path).write_text(json.dumps(data,indent=2)+'\n')

def parse_gcode(text,offset):
    """Pinned single-tool, mm, XY-plane Bambu G-code; explicit rejection otherwise.

    Coordinates are shifted by the saved profile extruder offset to match the
    oriented mesh. Only feature-labelled positive extrusion in print layers is
    visualized. Travel, purge, custom code and retractions are not support.
    """
    pos=np.zeros(4);xyz_absolute=True;e_absolute=True;feature='';layer=0;zheight=None
    records=[];support=0.;object_segments=[]
    for line in text.splitlines():
        if line.startswith('; Z_HEIGHT:'):layer+=1;zheight=float(line.split(':',1)[1])
        if line.startswith(('; FEATURE:',';TYPE:')):feature=line.split(':',1)[1].strip()
        cmd=line.split(';',1)[0].strip();fields=cmd.split()
        if not fields:continue
        op=fields[0];vals={k:float(v) for k,v in re.findall(r'\b([XYZEIJR])('+NUMBER+r')',cmd)}
        if op in ('G20','G18','G19'):raise ValueError('Unsupported G-code units/arc plane: '+op)
        if op in ('G90','G91'):xyz_absolute=op=='G90';continue
        if op in ('M82','M83'):e_absolute=op=='M82';continue
        if op=='G92':
            for i,k in enumerate('XYZE'):
                if k in vals:pos[i]=vals[k]
            continue
        if op not in ('G0','G1','G2','G3'):continue
        new=pos.copy()
        for i,k in enumerate('XYZ'):
            if k in vals:new[i]=vals[k] if xyz_absolute else pos[i]+vals[k]
        if 'E' in vals:new[3]=vals['E'] if e_absolute else pos[3]+vals['E']
        extrusion=new[3]-pos[3]
        moving=any(k in vals for k in ('X','Y','I','J','R'))
        if layer and extrusion>0 and moving and feature.lower()!='custom':
            points=np.array([pos[:3],new[:3]])
            if op in ('G2','G3'):
                if 'R' in vals or not any(k in vals for k in ('I','J')):raise ValueError('Unsupported arc encoding')
                center=pos[:2]+[vals.get('I',0),vals.get('J',0)]
                radius=float(np.linalg.norm(pos[:2]-center))
                if radius<1e-9 or abs(np.linalg.norm(new[:2]-center)-radius)>.02:raise ValueError('Invalid arc radius')
                a=math.atan2(pos[1]-center[1],pos[0]-center[0]);b=math.atan2(new[1]-center[1],new[0]-center[0])
                sweep=(b-a)%(2*math.pi) if op=='G3' else -((a-b)%(2*math.pi))
                if abs(sweep)<1e-10:sweep=2*math.pi if op=='G3' else -2*math.pi
                step=min(.05,2*math.acos(max(-1,1-.01/max(radius,.01))))
                n=max(1,math.ceil(abs(sweep)/step));t=np.linspace(0,1,n+1)
                points=np.column_stack([center[0]+radius*np.cos(a+sweep*t),center[1]+radius*np.sin(a+sweep*t),pos[2]+(new[2]-pos[2])*t])
                points[0]=pos[:3];points[-1]=new[:3]
            points[:,:2]+=offset
            seg=np.stack([points[:-1],points[1:]],axis=1)
            kind=feature.lower()
            if 'support' in kind or 'raft' in kind:
                support+=extrusion
                records.append(dict(layer=layer,z_mm=zheight,feature=feature,filament_mm=extrusion,segments=seg))
            elif not any(k in kind for k in ('skirt','brim','wipe','prime')):object_segments.extend(seg)
        pos=new
    return records,np.asarray(object_segments).reshape((-1,2,3)),support

def affine(value):
    a=np.array([float(v) for v in value.split()]).reshape(4,3)
    if not np.isfinite(a).all() or abs(np.linalg.det(a[:3]))<1e-9:raise ValueError('Invalid automatic transform')
    return a

def to_source(points,transforms,translation):
    out=np.array(points,dtype=float)
    for key in ('build','component'):
        a=affine(transforms[key]);out=(out-a[3])@np.linalg.inv(a[:3])
    return out-np.array(translation)

def export_paths(path,records,transforms,translation):
    """Compressed numeric arrays, never expanded into agent feedback text."""
    started=time.monotonic()
    segments=np.concatenate([r['segments'] for r in records])
    cad=to_source(segments.reshape((-1,3)),transforms,translation).reshape((-1,2,3))
    names=sorted({r['feature'] for r in records})
    layers=np.concatenate([np.full(len(r['segments']),r['layer'],dtype=np.uint32) for r in records])
    features=np.concatenate([np.full(len(r['segments']),names.index(r['feature']),dtype=np.uint16) for r in records])
    heights=np.concatenate([np.full(len(r['segments']),r['z_mm'],dtype=np.float64) for r in records])
    np.savez_compressed(path,segments_cad_mm=cad,layer_number=layers,
                        plate_layer_z_mm=heights,feature_index=features,
                        feature_names=np.asarray(names,dtype=str),
                        coordinate_frame=np.asarray('original_assembly_STEP_world'),units=np.asarray('mm'))
    return dict(format='numpy-npz-support-paths-v1',segment_count=len(cad),
                bytes=Path(path).stat().st_size,sha256=digest(path),
                export_seconds=time.monotonic()-started,
                coordinate_frame='original_assembly_STEP_world',units='mm',
                arc_chord_bound_mm=.01,
                description='Every parsed support/raft centerline segment; no overview sampling, no bead width or solid support mesh. Load with numpy.load(..., allow_pickle=False); do not print the full arrays.')

def bounds(points):
    p=np.asarray(points).reshape((-1,3));return [p.min(axis=0).tolist(),p.max(axis=0).tolist()]

def sampled(values,limit=12000):return values[::max(1,math.ceil(len(values)/limit))]

def preview(path,identity,mesh,records,objects,layers):
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    import trimesh
    fig,axs=plt.subplots(2,2,figsize=(12,8))
    supports=np.concatenate([r['segments'] for r in records])
    for ax,dims,title in [(axs[0,0],[0,1],'Top view'),(axs[0,1],[0,2],'Side view')]:
        ax.add_collection(LineCollection(sampled(objects)[:,:,dims],colors='#7c8999',linewidths=.25,alpha=.2))
        ax.add_collection(LineCollection(sampled(supports)[:,:,dims],colors='#e86027',linewidths=.5,alpha=.65))
        ax.autoscale();ax.set_title(title+' — automatic orientation');ax.set_aspect('equal',adjustable='datalim')
        ax.set_xlabel('Plate X (mm)');ax.set_ylabel('Plate '+('Y' if dims[1]==1 else 'Z')+' (mm)')
    for ax,lr in zip(axs[1],layers):
        z=lr['z_mm'];cut=min(max(z-.08,mesh.bounds[0,2]+1e-5),mesh.bounds[1,2]-1e-5)
        section=trimesh.intersections.mesh_plane(mesh,[0,0,1],[0,0,cut])
        if len(section):ax.add_collection(LineCollection(section[:,:,:2],colors='#334155',linewidths=.8))
        seg=np.concatenate([r['segments'] for r in records if r['layer']==lr['layer']])
        ax.add_collection(LineCollection(sampled(seg)[:,:,:2],colors='#e86027',linewidths=.8))
        ax.autoscale();ax.set_aspect('equal',adjustable='datalim');ax.set_title(f"Support layer {lr['layer']} — Z={z:.2f} mm")
        ax.set_xlabel('Plate X (mm)');ax.set_ylabel('Plate Y (mm)')
    if len(layers)==1:axs[1,1].axis('off')
    fig.suptitle(identity+' — actual generated support paths',fontsize=15)
    fig.text(.5,.025,'Orange: support/raft extrusion • Gray: part paths; dark: CAD section\nPlate coordinates; supports locate affected regions, not an exact CAD-face diagnosis. Overview paths may be sampled.',ha='center',fontsize=9)
    fig.tight_layout(rect=[0,.07,1,.95]);fig.savefig(path,dpi=130);plt.close(fig)

def generate(run,output=None):
    """Output is a small portable package; historical inputs can be read-only."""
    started=time.monotonic();run=Path(run);out=Path(output) if output else run/'manufacturing_feedback';out.mkdir(parents=True,exist_ok=True)
    report=run/'manufacturing_result.json';data=json.loads(report.read_text())
    preparation={p['instance_id']:p for p in json.loads((run/'slicing/preparation.json').read_text())}
    result=dict(version='support-location-feedback-v2',scores_modified=False,model_calls=0,
                manufacturing_report_sha256=digest(report),parts=[],limitations=[
                    'Actual support-toolpath locations, not proof that no support-free orientation exists.',
                    'Plate locations corrected by saved single-extruder offset; CAD locations invert saved orient/arrange and initial translation.',
                    'Bounds enclose support centerlines, not exact overhang faces or bead widths; arc approximation <=0.01mm.',
                    'No slicer reruns, orientation search, geometry changes or engineering score changes.'])
    for index,part in enumerate(data['part_results']):
        identity=part['instance_id'];row=dict(instance_id=identity,criterion_status=part['status'],reason=part.get('reason',''),
            support_filament_mm=part.get('support_extrusion_filament_mm'),required_support_filament_mm=0)
        result['parts'].append(row)
        if not row['support_filament_mm']:
            row['diagnostic_status']='NO_GENERATED_SUPPORT' if row['support_filament_mm']==0 else 'UNAVAILABLE'
            continue
        try:
            d=run/'slicing'/identity
            if not d.resolve().is_relative_to((run/'slicing').resolve()):raise ValueError('Unsafe occurrence path')
            from manufacturing_coordinates import extruder_offset
            settings=json.loads((d/'effective-settings.json').read_text())
            offset=np.array(extruder_offset(settings))
            records,objects,total=parse_gcode((d/'plate_1.gcode').read_text(),offset)
            if not records or abs(total-row['support_filament_mm'])>max(1e-5,abs(total)*1e-7):raise ValueError('Located support extrusion does not reconcile with scored slicer result')
            allpoints=np.concatenate([r['segments'].reshape((-1,3)) for r in records])
            layers={}
            for r in records:
                lr=layers.setdefault(r['layer'],dict(layer=r['layer'],z_mm=r['z_mm'],filament_mm=0.,interface_filament_mm=0.))
                lr['filament_mm']+=r['filament_mm']
                if 'interface' in r['feature'].lower():lr['interface_filament_mm']+=r['filament_mm']
            ranked=sorted(layers.values(),key=lambda l:(l['interface_filament_mm'],l['filament_mm']),reverse=True)
            selected=ranked[:1]
            if len(ranked)>1:selected.append(max((l for l in ranked if l is not selected[0]),key=lambda l:abs(l['z_mm']-selected[0]['z_mm'])))
            source=to_source(allpoints,part['automatic_transforms'],preparation[identity]['initial_translation_mm'])
            row.update(diagnostic_status='AVAILABLE',plate_support_bounds_mm=bounds(allpoints),source_cad_support_bounds_mm=bounds(source),
                support_layer_count=len(layers),selected_layers=selected,extruder_offset_mm=offset.tolist(),
                automatic_transforms=part['automatic_transforms'],initial_translation_mm=preparation[identity]['initial_translation_mm'],
                input_hashes={str(f.relative_to(run)):digest(f) for f in [d/'plate_1.gcode',d/'effective-settings.json',d/'oriented.stl']})
            import trimesh
            mesh=trimesh.load(d/'oriented.stl',force='mesh');filename=f'part_{index:03d}_support.png'
            preview(out/filename,identity,mesh,records,objects,selected);row['image']='manufacturing_feedback/'+filename
            row['image_sha256']=digest(out/filename)
            path_name=f'part_{index:03d}_support_paths.npz'
            row['support_paths']=dict(file='manufacturing_feedback/'+path_name,
                **export_paths(out/path_name,records,part['automatic_transforms'],preparation[identity]['initial_translation_mm']))
            write(out/f'part_{index:03d}_locations.json',dict(row,layers=list(layers.values())))
        except Exception as exc:
            row.update(diagnostic_status='UNAVAILABLE',diagnostic_error=str(exc))
    result['elapsed_seconds']=time.monotonic()-started;write(out/'index.json',result)
    lines=['# Manufacturing support locations','',
           'These are existing evaluator findings. Orange paths show generated support/raft; no scores were changed.',
           'Coordinates are in mm. Source CAD bounds locate SUPPORT paths, not exact offending faces.',
           'Optional 3D paths: use each linked NPZ with numpy.load(path, allow_pickle=False).',
           'segments_cad_mm has shape (N,2,3): start/end XYZ in the ORIGINAL assembly STEP world frame, in mm.',
           'layer_number and plate_layer_z_mm identify print layers; feature_names[feature_index] labels support/raft types.',
           'Plot or filter arrays locally. Do not paste/dump full arrays into model context. The image and summary remain the default.',
           'Example: with np.load(path, allow_pickle=False) as f: segments = f["segments_cad_mm"][f["layer_number"] == selected_layer]', '']
    for p in result['parts']:
        if p['criterion_status']=='PASS':continue
        lines.extend([f"## {p['instance_id']}",p['reason']])
        if p['diagnostic_status']=='AVAILABLE':
            b=p['source_cad_support_bounds_mm'];lines.append('Support bounds in original assembly CAD: '+', '.join(f'{a} {b[0][i]:.2f} to {b[1][i]:.2f}' for i,a in enumerate('XYZ'))+'.')
            lines.append('Selected print layers: '+', '.join(f"{l['layer']} (plate Z {l['z_mm']:.2f})" for l in p['selected_layers'])+'.')
            lines.append(f"![{p['instance_id']} support]({Path(p['image']).name})")
            paths=p.get('support_paths')
            if paths:lines.append(f"Optional [3D support paths]({Path(paths['file']).name}): {paths['segment_count']} segments, {paths['bytes']} bytes; load locally, do not dump coordinates.")
        else:lines.append('Support-location preview: '+p['diagnostic_status']+'. '+p.get('diagnostic_error',''))
        lines.append('')
    (out/'index.md').write_text('\n'.join(lines)+'\n');return result

def feedback_text(run):
    p=Path(run)/'manufacturing_feedback/index.json'
    if not p.exists():return ''
    data=json.loads(p.read_text());lines=['\nMF-01 support-location evidence (all failing parts):','See manufacturing_feedback/index.md for images, print layers and original-CAD support bounds.', 'Optional compressed 3D paths are linked there; load/filter with Python only when needed, without dumping arrays into context.']
    for r in data.get('parts',[]):
        if r['criterion_status']=='PASS':continue
        n=r.get('support_filament_mm');line=f"- {r['instance_id']}: support {n:.3f} mm filament; required 0." if n is not None else f"- {r['instance_id']}: slicing evidence unavailable."
        if r['diagnostic_status']=='AVAILABLE':
            b=r['source_cad_support_bounds_mm'];line+=' Support-path CAD bounds '+', '.join(f'{a}={b[0][i]:.2f}..{b[1][i]:.2f}' for i,a in enumerate('XYZ'))+' mm; image '+r['image']+'.'
        else:line+=' Preview '+r['diagnostic_status']+'; '+r.get('diagnostic_error',r.get('reason',''))
        lines.append(line)
    if not data.get('parts'):lines.append('- Preview unavailable: '+data.get('error','No diagnostics produced.'))
    return '\n'.join(lines)+'\n'

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
    print(json.dumps({k:v for k,v in generate(a.run,a.output).items() if k!='parts'}))
