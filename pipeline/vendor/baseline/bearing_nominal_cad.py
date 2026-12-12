"""CAD evidence for nominal bearing support; run with the pinned FreeCAD Python.

Select declared ring seats and connection faces, never execute submitted code.
No fit stress, sourcing, FEM, slicer or assembly-path checks are run here.
"""
import json,math
from pathlib import Path
import FreeCAD as A
import Part
import numpy as np
from cad import objects,volume_centroid
from common import sha
from bearing_nominal_network import basis,vec

EPS=1e-5

def interval(shape,axis):
    q=shape.copy()
    rot=A.Rotation(A.Vector(*axis),A.Vector(0,0,1));q.Placement=A.Placement(A.Vector(),rot).multiply(q.Placement)
    b=q.optimalBoundingBox(False,False)
    return [b.ZMin,b.ZMax]

def cylinder(face):
    s=face.Surface
    if type(s).__name__!='Cylinder':raise ValueError('Cylindrical seat required by this geometry adapter')
    ax=np.array(list(s.Axis),float);ax/=np.linalg.norm(ax)
    return dict(radius_mm=s.Radius,axis=ax.tolist(),center_mm=list(s.Center),interval_mm=interval(face,ax.tolist()),orientation=face.Orientation)

def parallel(a,b):return float(np.linalg.norm(np.cross(a,b)))<=1e-7

def patch_pair(af,bf):
    common=af.common(bf);area=common.Area;distance=af.distToShape(bf)[0]
    if area<=1e-6 or distance>EPS:raise ValueError('No measured common mating patch')
    opposed=False
    for vertex in common.Vertexes:
        point=vertex.Point
        an=af.normalAt(*af.Surface.parameter(point));bn=bf.normalAt(*bf.Surface.parameter(point))
        if an.dot(bn)<-1+1e-7:opposed=True;break
    if not opposed:raise ValueError('Mating patch normals do not oppose each other')
    return dict(kind='common_patch',surface_types=[type(f.Surface).__name__ for f in (af,bf)],
                area_mm2=area,distance_mm=distance,opposed_normals_verified=True)

def seat_pair(af,bf):
    a,b=cylinder(af),cylinder(bf);axis=np.array(a['axis']);delta=np.array(b['center_mm'])-a['center_mm']
    offset=float(np.linalg.norm(delta-axis*(delta@axis)))
    if not parallel(axis,b['axis']) or offset>EPS:raise ValueError('Mating cylindrical axes do not coincide')
    ia=interval(af,axis.tolist());ib=interval(bf,axis.tolist());overlap=min(ia[1],ib[1])-max(ia[0],ib[0])
    if overlap<=EPS:raise ValueError('No positive axial seat engagement')
    if a['orientation']==b['orientation']:raise ValueError('Seat faces do not identify opposed male/female surfaces')
    hole=a if a['orientation']=='Reversed' else b;shaft=b if a['orientation']=='Reversed' else a
    return dict(kind='coaxial_seat',axis_offset_mm=offset,overlap_mm=overlap,
        hole_diameter_mm=2*hole['radius_mm'],shaft_diameter_mm=2*shaft['radius_mm'],
        diametral_clearance_mm=2*(hole['radius_mm']-shaft['radius_mm']),axis=axis.tolist(),axis_point_mm=a['center_mm'])

def measure(source):
    source=Path(source);load=lambda n:json.loads((source/n).read_text())
    manifest=load('design_manifest.json');rot=load('rotational_support.json');interfaces=load('structural_interfaces.json')
    for doc in [rot,interfaces]:
        if doc.get('assembly_step_sha256')!=sha(source/'assembly.step'):raise ValueError('Mating references are not bound to this exact STEP')
    if rot.get('units')!='mm':raise ValueError('Explicit millimetre units required')
    shapes=objects(source/'assembly.step');meta={p['instance_id']:p for p in manifest['instances']}
    if set(shapes)!=set(meta):raise ValueError('STEP and manifest occurrence inventories differ')
    fits={f['interface_id']:f for f in load('fit_table.json').get('records',[])} if (source/'fit_table.json').exists() else {}
    parts={n:dict(center_mm=list(volume_centroid(s)),valid=True,volume_mm3=s.Volume) for n,s in shapes.items()}
    def face(ref):
        who,index=ref.rsplit(':Face',1);index=int(index)
        if index<1:raise ValueError('Invalid face index')
        return who,shapes[who].Faces[index-1]
    connections=[]
    for c in interfaces['connections']:
        row=dict(id=c['id'],a=c['a'],b=c['b'],status='UNRESOLVED',measurements=[])
        if c['mechanism'] in ('rolling_bearing','supplied_motor','gear_mesh'):
            row.update(status='SPECIAL',reason='Handled by declared-bearing/motor/gear identity rules');connections.append(row);continue
        try:
            if c['a'] not in shapes or c['b'] not in shapes:raise ValueError('Unknown connection endpoint')
            if not c.get('mating_faces'):raise ValueError('No mating faces supplied')
            indices=[]
            for ar,br in c['mating_faces']:
                an,af=face(ar);bn,bf=face(br)
                if {an,bn}!={c['a'],c['b']}:raise ValueError('Mating faces do not belong to connection endpoints')
                if an!=c['a']:ar,br=br,ar;af,bf=bf,af
                indices.append((int(ar.rsplit(':Face',1)[1]),int(br.rsplit(':Face',1)[1])))
                kinds=[type(f.Surface).__name__ for f in (af,bf)]
                if kinds==['Cylinder','Cylinder']:m=seat_pair(af,bf)
                else:m=patch_pair(af,bf)
                m['face_refs']=[ar,br];row['measurements'].append(m)
                if m['kind']=='coaxial_seat' and c.get('free_dofs'):
                    z=vec(c['frame']['axis']);basis(z)
                    delta=vec(c['frame']['origin_mm'])-vec(m['axis_point_mm'])
                    if not parallel(z,m['axis']) or np.linalg.norm(delta-z*(delta@z))>EPS:
                        raise ValueError('Declared sliding/rotation frame disagrees with measured seat axis')
            row['mating_geometry_verified']=True
            if c['mechanism']=='interference_fit' or (c['mechanism']=='bolted' and all(m['kind']=='coaxial_seat' for m in row['measurements'])):
                if any(m['kind']!='coaxial_seat' for m in row['measurements']):raise ValueError('Press-seat adapter requires opposed coaxial cylinders')
                for m in row['measurements']:
                    # Positive CAD clearance can be a manufacturing compensation,
                    # but requires an explicit fit record binding these exact faces.
                    matching=[fits[k] for k in c.get('fit_ids',[]) if k in fits and set(fits[k].get('face_ids',[]))==set(m['face_refs'])]
                    if not matching:raise ValueError('Fitted attachment lacks an exact-face fit record')
                    if not any(abs(f.get('nominal_hole_diameter_mm',float('inf'))-m['hole_diameter_mm'])<=EPS and abs(f.get('nominal_shaft_diameter_mm',float('inf'))-m['shaft_diameter_mm'])<=EPS for f in matching):raise ValueError('Fit record dimensions disagree with CAD')
                    m['nominal_attachment_assumption']='Declared fitted interface idealized as constrained; sign/magnitude is recorded, not a stress or printer-fit verdict'
            if c['mechanism']=='bolted':
                hardware=set(c.get('hardware',[]))|{c['a'],c['b']}
                if not hardware<=set(meta):raise ValueError('Unknown securing hardware')
                if not any(set(meta[n].get('roles',[]))&{'FASTENER','INSERT'} for n in hardware):raise ValueError('Bolted attachment has no identified fastening hardware')
            elif c['mechanism']=='form_closure':
                from contact_geometry import measure as contacts
                from contact_constraints import analyze
                p=np.array(c['frame']['origin_mm']);axes=np.array(basis(c['frame']['axis'],c['frame'].get('x_axis')))
                raw=contacts(shapes[c['a']],shapes[c['b']],indices,p.tolist())
                if raw.get('status')=='MODEL_INAPPLICABLE':raise ValueError(raw['reason'])
                local=[dict(point_mm=(axes@(np.array(w['point_mm'])-p)).tolist(),normal=(axes@np.array(w['normal'])).tolist()) for w in raw.get('witnesses',[])]
                closure=analyze(local,[0,0,0]);row['measured_locked_dofs']=closure['locked_dofs'];row['contact_certificate']=closure
                if not closure['locked_dofs']:raise ValueError('No bilateral constraint established by measured form closure')
            elif c['mechanism']=='interference_fit':pass
            elif c['mechanism']=='integral':
                raise ValueError('Distinct STEP bodies labeled integral require a separately verified rigid adapter')
            else:raise ValueError('Unrecognized attachment mechanism; request agent interpretation')
            row['status']='PASS'
        except (ValueError,KeyError,IndexError,TypeError) as e:row.update(reason=str(e))
        connections.append(row)
    # A nominal clamp needs an installed fastener with both threaded engagement
    # and an actual head/retaining contact. Merely naming a remote screw is not
    # a certificate. Thread dimensions and face engagement were measured above.
    byid={c['id']:c for c in interfaces['connections']}
    good=[r for r in connections if r['status']=='PASS']
    threaded=set();headed=set();adj={n:set() for n in shapes}
    for r in good:
        c=byid[r['id']]
        adj[c['a']].add(c['b']);adj[c['b']].add(c['a'])
        if c['mechanism']!='bolted':continue
        for n in [c['a'],c['b']]:
            if 'FASTENER' not in meta[n].get('roles',[]):continue
            if any(m['kind']=='coaxial_seat' for m in r['measurements']) and c.get('fit_ids'):threaded.add(n)
            if any(m['kind']=='common_patch' for m in r['measurements']):headed.add(n)
    for r in good:
        c=byid[r['id']]
        if c['mechanism']!='bolted' or all(m['kind']=='coaxial_seat' for m in r['measurements']):continue
        candidates=(set(c.get('hardware',[]))|{c['a'],c['b']})&threaded&headed
        reachable={c['a']};pending=list(reachable)
        while pending:
            for n in adj[pending.pop()]-reachable:reachable.add(n);pending.append(n)
        if not candidates&reachable:
            r.update(status='UNRESOLVED',reason='Clamp lacks a named geometrically connected fastener with thread engagement and head contact')
        else:r['nominal_fasteners']=sorted(candidates&reachable)
    bearings=[];ring_ids={b[k]['instance'] for b in rot['bearings'] for k in ('inner_ring','outer_ring')}
    for b in rot['bearings']:
        row=dict(bearing_id=b['bearing_id'],status='UNRESOLVED')
        try:
            inn=b['inner_ring']['instance'];out=b['outer_ring']['instance']
            if inn==out or inn not in shapes or out not in shapes:raise ValueError('Two distinct actual bearing rings required')
            axis=np.array(b['axis']['direction'],float);basis(axis);origin=np.array(b['axis']['origin_mm'],float)
            rings=[]
            for n in [inn,out]:
                cs=[cylinder(f) for f in shapes[n].Faces if type(f.Surface).__name__=='Cylinder' and parallel(list(f.Surface.Axis),axis)]
                if not cs:raise ValueError('No ring-axis cylindrical geometry; another validated adapter required')
                if 'BEARING' not in meta[n].get('roles',[]):raise ValueError('Ring occurrence is not labeled BEARING')
                if not any(abs(abs(f.ParameterRange[1]-f.ParameterRange[0])-2*math.pi)<1e-7 for f in shapes[n].Faces if type(f.Surface).__name__=='Cylinder' and parallel(list(f.Surface.Axis),axis)):
                    raise ValueError('No complete circumferential ring surface; split/nonstandard ring requires a validated adapter')
                for c in cs:
                    delta=np.array(c['center_mm'])-origin
                    if np.linalg.norm(delta-axis*(delta@axis))>EPS:raise ValueError('Declared bearing axis disagrees with ring geometry')
                lo,hi=interval(shapes[n],axis.tolist());rings.append(dict(instance=n,rmin_mm=min(c['radius_mm'] for c in cs),rmax_mm=max(c['radius_mm'] for c in cs),axial_interval_mm=[lo,hi],center_coordinate_mm=(lo+hi)/2))
            ri,ro=rings
            if ri['rmax_mm']>=ro['rmin_mm']-EPS:raise ValueError('Inner and outer rings have no protected radial separation')
            if abs(ri['center_coordinate_mm']-ro['center_coordinate_mm'])>EPS:raise ValueError('Offset bearing rings require explicit supported bearing-center adapter')
            point=origin+axis*(ri['center_coordinate_mm']-origin@axis)
            proxy=b.get('internal_proxy');intrusions=[]
            expected={inn,out}|({proxy} if proxy else set())
            if set(b['solids'])!=expected or len(b['solids'])!=len(expected):raise ValueError('Bearing solids must be exactly its rings and optional protected proxy')
            for key,actual in [('bore_mm',2*ri['rmin_mm']),('outer_diameter_mm',2*ro['rmax_mm']),('width_mm',ri['axial_interval_mm'][1]-ri['axial_interval_mm'][0])]:
                if key in b and abs(b[key]-actual)>EPS:raise ValueError('Declared bearing dimension disagrees with actual rings: '+key)
            lo=max(r['axial_interval_mm'][0] for r in rings);hi=min(r['axial_interval_mm'][1] for r in rings)
            start=origin+axis*(lo-origin@axis)
            annulus=Part.makeCylinder(ro['rmin_mm'],hi-lo,A.Vector(*start),A.Vector(*axis)).cut(Part.makeCylinder(ri['rmax_mm'],hi-lo,A.Vector(*start),A.Vector(*axis)))
            if proxy:
                if proxy not in shapes:raise ValueError('Missing protected proxy')
                if shapes[proxy].cut(annulus).Volume>1e-7:raise ValueError('Protected proxy extends outside actual inter-ring envelope')
            if proxy:
                if proxy not in shapes or proxy in ring_ids:raise ValueError('Invalid protected internal proxy identity')
            core=annulus
            for n,s in shapes.items():
                if n in set(b['solids']):continue
                if not core.BoundBox.intersect(s.BoundBox):continue
                # Boundary distance can be positive for a fully contained solid.
                # Only the Boolean intersection can rule out interior intrusion.
                volume=core.common(s).Volume
                if volume>1e-7:intrusions.append(dict(instance=n,volume_mm3=volume))
            row.update(status='PASS',point_mm=point.tolist(),axis=axis.tolist(),rings=rings,
                       width_mm=min(r['axial_interval_mm'][1]-r['axial_interval_mm'][0] for r in rings),protected_intrusions=intrusions)
        except (ValueError,KeyError,TypeError) as e:row['reason']=str(e)
        bearings.append(row)
    anchors=[]
    for ref in manifest.get('fixture_face_ids',[]):
        n,f=face(ref)
        if type(f.Surface).__name__!='Plane' or f.Area<=1:raise ValueError('Invalid prescribed fixture face')
        anchors.append(n)
    return dict(parts=parts,connections=connections,bearings=bearings,fixture_instances=sorted(set(anchors)),
                scope='Targeted actual ring, seat and declared connection measurements; inter-ring annulus intrusion at installed pose. No full-cycle collision or fit-capacity claim.')
