"""One shared immutable B-rep pass, including actual interface measurements.

Run under the pinned FreeCAD interpreter. Submitted Python is never executed.
All labels/face references are hypotheses until checked against the STEP.
"""
import sys,math,json,csv
from pathlib import Path
import FreeCAD as A
import Part,Import,MeshPart
import numpy as np
from scipy.signal import find_peaks
from common import write,read,sha

EPS=1e-6
def volume_centroid(shape):
    """Volume-weighted centroid independent of Solid/Compound representation.

    Keep the original shape and face indices. Do not fuse or tessellate geometry.
    Occurrence validation in objects() still requires one valid solid.
    """
    solids=shape.Solids
    volume=sum(s.Volume for s in solids)
    if not solids or volume<=EPS:raise ValueError('No positive-volume solid for centroid')
    center=A.Vector(0,0,0)
    for solid in solids:center+=solid.CenterOfMass*solid.Volume
    return center/volume

def box(s):
    b=s.optimalBoundingBox(False,False)
    return [[b.XMin,b.YMin,b.ZMin],[b.XMax,b.YMax,b.ZMax]]
def objects(path):
    doc=A.openDocument(str(path)) if path.suffix.lower()=='.fcstd' else A.newDocument('Step')
    if path.suffix.lower()!='.fcstd':Import.insert(str(path),doc.Name)
    out={}
    # A PartDesign Body owns its feature history; only its final shape is an
    # occurrence. Organizational groups/parts own no additional material.
    history={child.Name for body in doc.Objects if body.TypeId=='PartDesign::Body'
             for child in getattr(body,'Group',[])}
    for o in doc.Objects:
        if o.Name in history:continue
        if o.TypeId in ('App::Part','App::DocumentObjectGroup','App::DocumentObjectGroupPython'):continue
        if not hasattr(o,'Shape') or o.Shape.isNull() or not o.Shape.Solids:continue
        if o.Label in out:raise ValueError('Duplicate occurrence '+o.Label)
        if len(o.Shape.Solids)!=1 or not o.Shape.isValid():raise ValueError('Invalid/multiple solids '+o.Label)
        from cad_copy import clone
        try:s=clone(o.Shape)
        except (ValueError, RuntimeError) as exc:
            raise RuntimeError('CAD occurrence '+o.Label+' in '+str(path)+': '+str(exc)) from exc
        if hasattr(o,'getGlobalPlacement'):s.Placement=o.getGlobalPlacement().multiply(o.Placement.inverse()).multiply(s.Placement)
        if not s.isValid():raise RuntimeError('World placement produced invalid CAD geometry: '+o.Label)
        out[o.Label]=s
    if not out:raise ValueError('Empty assembly')
    return out
def surface(f,i):
    s=f.Surface;d={'face':i,'type':type(s).__name__,'area_mm2':f.Area,'center_mm':list(f.CenterOfMass),'bbox_mm':box(f),'orientation':f.Orientation}
    if type(s).__name__=='SurfaceOfExtrusion':
        I=f.MatrixOfInertia
        d['inertia_com_mm4']=[[getattr(I,'A%d%d'%(a,b)) for b in (1,2,3)] for a in (1,2,3)]
    if type(s).__name__=='Cylinder':
        from translation_contacts import interval
        lo,hi=interval(f,s.Axis)
        d.update(axial_length_mm=hi-lo,axial_interval_mm=[lo,hi],angular_span_rad=abs(f.ParameterRange[1]-f.ParameterRange[0]))
    for k in ['Radius','SemiAngle','MajorRadius','MinorRadius']:
        if hasattr(s,k):d[k]=float(getattr(s,k))
    for k in ['Center','Axis','Apex']:
        if hasattr(s,k):d[k]=list(getattr(s,k))
    return d
def radial_upper(shape,origin):
    # Every extremum of radial distance is on the B-rep boundary. For these
    # straight-extruded/turned profiles, edge-wise bounds cover the surface too.
    # Unknown curved surfaces are bounded by their exact OCC boxes, conservatively.
    r=0.;arc_witness=0.;methods=set()
    for f in shape.Faces:
        if type(f.Surface).__name__ not in ('Plane','Cylinder','Cone'):
            b=box(f);r=max(r,*(math.hypot(x-origin[0],y-origin[1])for x in (b[0][0],b[1][0])for y in (b[0][1],b[1][1])));methods.add('curved-face-box-upper')
    for e in shape.Edges:
        c=e.Curve
        if type(c).__name__=='Circle' and abs(abs(c.Axis.z)-1)<1e-12:
            from arc_bounds import radial_bounds
            p0=c.value(0);p1=c.value(math.pi/2);center=[c.Center.x,c.Center.y]
            u=[(p0.x-center[0])/c.Radius,(p0.y-center[1])/c.Radius];v=[(p1.x-center[0])/c.Radius,(p1.y-center[1])/c.Radius]
            try:
                _,maximum=radial_bounds(center,u,v,c.Radius,e.FirstParameter,e.LastParameter,origin)
                r=max(r,maximum);arc_witness=max(arc_witness,maximum);methods.add('trimmed-circle-analytic')
            except ValueError:
                r=max(r,math.hypot(c.Center.x-origin[0],c.Center.y-origin[1])+c.Radius);methods.add('full-circle-upper')
        elif type(c).__name__=='Circle' and abs(c.Axis.z)>.999999:
            r=max(r,math.hypot(c.Center.x-origin[0],c.Center.y-origin[1])+c.Radius);methods.add('full-circle-upper')
        elif type(c).__name__ in ('Line','LineSegment'):
            r=max(r,*(math.hypot(v.Point.x-origin[0],v.Point.y-origin[1])for v in e.Vertexes));methods.add('line-endpoint')
        else:
            b=box(e);r=max(r,*(math.hypot(x-origin[0],y-origin[1])for x in (b[0][0],b[1][0])for y in (b[0][1],b[1][1])));methods.add('edge-box-upper')
    lower=max(math.hypot(v.Point.x-origin[0],v.Point.y-origin[1])for v in shape.Vertexes)
    lower=max(lower,arc_witness)
    upper=max(r,lower);containment=None
    if upper-lower>1e-4:
        # A conservative box can combine mutually exclusive XY extrema. Test a
        # candidate cylinder against the complete original solid, never samples.
        # Empty Boolean difference is a sufficient containment certificate at
        # the existing CAD tolerance. A residual or kernel error keeps the bound.
        from radial_containment import certify
        containment=certify(shape,origin,lower+1e-6)
        if containment['certified']:
            upper=containment['radius_mm'];methods.add('whole-solid-cylinder-containment')
    return {'radius_lower_mm':lower,'radius_upper_mm':upper,'methods':sorted(methods),
            'containment_certificate':containment}
def cyl_faces(s):
    return [surface(f,i)for i,f in enumerate(s.Faces,1)if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Axis.z)>.999999]
def common_bbox(a,b,margin=0):
    x,y=a.BoundBox,b.BoundBox
    return x.XMax+margin>=y.XMin and y.XMax+margin>=x.XMin and x.YMax+margin>=y.YMin and y.YMax+margin>=x.YMin and x.ZMax+margin>=y.ZMin and y.ZMax+margin>=x.ZMin
def tooth_section(shape,xy,z,expected_pitch,module,internal):
    plane=Part.makePlane(240,240,A.Vector(xy[0]-120,xy[1]-120,z),A.Vector(0,0,1))
    edges=shape.section(plane).Edges
    from section_profile import radial_profile,radial_at_angles,tooth_count
    lines=[[list(p) for p in e.discretize(Deflection=.004)] for e in edges]
    angle,r=radial_profile(lines,xy,internal)
    count=tooth_count(r,module)
    if count<5:raise ValueError('No resolved toothed radial envelope at '+str(z))
    inferred=2*(min(r)+module if internal else max(r)-module)/count
    # Verify candidate-axis periodicity using the full radial envelope. Off-axis
    # screw holes must not become the gear axis merely because they occur first.
    # Evaluate both directions on the same section. Interpolating a sampled
    # envelope aliases narrow roots when samples/teeth is not an integer.
    rotated=radial_at_angles(lines,xy,angle+2*math.pi/count,internal)
    periodicity=float(np.max(np.abs(r-rotated)))
    points=[[xy[0]+float(rr)*math.cos(float(aa)),xy[1]+float(rr)*math.sin(float(aa)),z] for aa,rr in zip(angle[::4],r[::4])]
    return dict(teeth=count,rmin=float(min(r)),rmax=float(max(r)),module_from_tip_standard_addendum_only=float(inferred),z_mm=z,axis_xy_mm=xy,profile_points=points,distance_from_pitch=abs(float((min(r)+max(r))/2)-expected_pitch),method='outermost-ray-envelope' if not internal else 'innermost-ray-envelope',section_tessellation_deflection_mm=.004,radial_samples=len(r),axis_periodicity_error_mm=periodicity)

def gear_measurements(man,shapes,bearings):
    from section_selection import candidate_intervals,select_common
    out=[]
    for k,stage in enumerate(man['stages'],1):
        m=stage['module_mm'];t=stage.get('teeth',{'sun':stage.get('sun_teeth'),'planet':stage.get('planet_teeth'),'ring':stage.get('ring_teeth')})
        specs=[];bounds=[];events=[]
        for role,ids in [('sun',[stage['sun']]),('planet',stage['planets']),('ring',[stage['ring']])]:
            for id in ids:
                b=box(shapes[id]);xy=[(b[0][0]+b[1][0])/2,(b[0][1]+b[1][1])/2] if role=='planet' else [0.,0.]
                spec=dict(instance_id=id,role=role,teeth=t[role],pitch=t[role]*m/2,xy=xy)
                if role=='planet':
                    from gear_axis_selection import candidates
                    cs=cyl_faces(shapes[id])
                    spec['axis_candidates']=candidates([c['Center'][:2] for c in cs]+[xy])
                specs.append(spec)
                bounds.append([b[0][2],b[1][2]])
                events.extend(v.Point.z for v in shapes[id].Vertexes)
        def measure(spec,z):
            if spec['role']=='planet':
                from gear_axis_selection import select
                return select(spec,z,lambda xy,zz: tooth_section(shapes[spec['instance_id']],xy,zz,spec['pitch'],m,False))
            return tooth_section(shapes[spec['instance_id']],spec['xy'],z,spec['pitch'],m,spec['role']=='ring')
        try:
            intervals=candidate_intervals(bounds,events)
            measured,selection=select_common(intervals,specs,measure)
        except ValueError as exc:
            measured=[dict(instance_id=s['instance_id'],role=s['role'],expected_teeth=s['teeth'],error=str(exc))for s in specs]
            selection=dict(status='FAIL',reason=str(exc),attempts=[])
        for row in measured:
            if 'z_mm' not in row:continue
            # Keep force application in the common, measured tooth plane. A
            # different longest axial face can belong to a hub or recess.
            row['tooth_load_plane_z_mm']=row['z_mm']
            if selection['status']=='PASS':row['tooth_axial_range_mm']=selection['event_interval_mm']
            row['section_selection']=selection
        out.append(dict(stage=k,declared=stage,measurements=measured,section_selection=selection))
    return out
def fit_measurements(records,shapes):
    from cylindrical_seats import pair_frame
    from translation_contacts import interval
    rows=[]
    for r in records:
        a=r.get('hole_occurrence');b=r.get('shaft_occurrence');id=r.get('id',r.get('interface_id'))
        row=dict(interface_id=id,submitted=r)
        if r.get('interpretation_error'):
            row['error']=r['interpretation_error'];rows.append(row);continue
        if a not in shapes or b not in shapes:
            row['error']='Unrecognized hole/shaft occurrence';rows.append(row);continue
        ac=[surface(f,i) for i,f in enumerate(shapes[a].Faces,1) if type(f.Surface).__name__=='Cylinder']
        bc=[surface(f,i) for i,f in enumerate(shapes[b].Faces,1) if type(f.Surface).__name__=='Cylinder'];pairs=[]
        # All declared exact references are binding; never silently choose a different seat.
        if 'face_ids' in r:
            from reference_contract import face_pair
            try:
                refs=face_pair(r)
                ac=[f for f in ac if f['face']==refs[a]];bc=[f for f in bc if f['face']==refs[b]]
            except ValueError as exc:
                row['error']=str(exc);rows.append(row);continue
        for x in ac:
            if x.get('orientation')!='Reversed':continue
            for y in bc:
                if y.get('orientation')!='Forward':continue
                frame=pair_frame(x,y,tolerance=1e-4)
                if frame is None:
                    from cylinder_engagement import measure as measure_engagement
                    frame=measure_engagement(shapes[a].Faces[x['face']-1],shapes[b].Faces[y['face']-1],x,y)
                if frame and frame['length_mm']>1e-4:
                    # Score declared mating diameters only to choose among verified
                    # coaxial cylinder pairs, never use them as measurements.
                    target=r.get('cad_hole_diameter_mm',2*x['Radius'])
                    cost=abs(2*x['Radius']-target)+abs(x['Radius']-y['Radius'])
                    pairs.append((cost,x,y,frame))
        if not pairs:row['error']='No coaxial overlapping cylindrical seat';rows.append(row);continue
        _,x,y,frame=min(pairs,key=lambda p:p[0]);length=frame['length_mm'];low,high=frame['axial_interval_mm']
        axis=A.Vector(*frame['axis']);origin=A.Vector(*frame['origin_mm'])
        row.update(hole_face=x,shaft_face=y,hole_diameter_mm=2*x['Radius'],shaft_diameter_mm=2*y['Radius'],diametral_clearance_mm=2*(x['Radius']-y['Radius']),seat_land_mm=length,seat_frame=frame)
        from fit_entry_geometry import entries
        cones=entries(shapes,a,b,x,y,axis)
        row['entry_cones']=cones
        # Exact B-rep ray intersections give reproducible thin-wall witnesses.
        # A witness below .8 proves failure. Finite rays never prove a global min.
        walls=[]
        seed=A.Vector(*np.eye(3)[np.argmin(np.abs(frame['axis']))]);u=axis.cross(seed);u.normalize();v=axis.cross(u)
        for distance in [.15*length,.5*length,.85*length]:
            for theta in np.linspace(0,2*np.pi,48,endpoint=False):
                dr=u*math.cos(theta)+v*math.sin(theta);start=origin+axis*distance+dr*(x['Radius']+.0001);end=start+dr*12
                line=Part.makeLine(start,end);cuts=shapes[a].section(line)
                ds=sorted((v.Point-start).Length for v in cuts.Vertexes)
                if shapes[a].isInside(start,1e-7,True) and ds:walls.append(ds[0]+.0001)
        row['wall_witness_min_mm']=min(walls) if walls else None;row['wall_samples']=len(walls)
        from wall_certificate import certify_axis
        row['wall_certificate']=certify_axis(shapes[a],frame['origin_mm'],frame['axis'],x['Radius'],length)
        row['wall_pass_certified']=row['wall_certificate']['certified']
        rows.append(row)
    return rows
def bearing_measurements(rs,shapes):
    groups=rs.get('rigid_groups',{});rows=[]
    for b in rs.get('bearings',[]):
        d={'bearing_id':b['bearing_id'],'declared':b,'rings':{}}
        for side in ['inner_ring','outer_ring']:
            rr=b.get(side,{});id=rr.get('instance');owner=rr.get('owner_group');s=shapes.get(id)
            if s is None:d['error']='Missing ring';continue
            cs=cyl_faces(s);bb=box(s);xy=[(bb[0][0]+bb[1][0])/2,(bb[0][1]+bb[1][1])/2]
            ring={'instance':id,'owner':owner,'cylinders':cs,'bbox_mm':bb,'axis_xy_mm':xy,'plane_z_mm':(bb[0][2]+bb[1][2])/2,'radius_min_mm':min(c['Radius'] for c in cs),'radius_max_mm':max(c['Radius']for c in cs),'axial_stops':{},'seat_contacts':[]}
            members=groups.get(owner,[])
            if isinstance(members,dict):members=members.get('instances',members.get('members',[]))
            for other in members:
                if other==id or other in b['solids'] or other not in shapes:continue
                ob=shapes[other]
                if not common_bbox(s,ob,.05):continue
                if s.distToShape(ob)[0]<.11:
                    for c in cyl_faces(ob):
                        if math.dist(c['Center'][:2],xy)<1e-4:
                            rradius=ring['radius_min_mm'] if side=='inner_ring' else ring['radius_max_mm']
                            dz=min(c['bbox_mm'][1][2],bb[1][2])-max(c['bbox_mm'][0][2],bb[0][2])
                            if abs(c['Radius']-rradius)<.15 and dz>1e-4:ring['seat_contacts'].append(dict(owner_instance=other,face=c['face'],radius_mm=c['Radius'],land_mm=dz,radial_delta_mm=c['Radius']-rradius))
                for sign in [-1,1]:
                    # Only axial face contact counts as a stop; radial press
                    # penetration must not be misclassified as axial retention.
                    z=bb[0][2] if sign<0 else bb[1][2]
                    ringfaces=[f for f in s.Faces if type(f.Surface).__name__=='Plane' and abs(abs(f.Surface.Axis.z)-1)<1e-6 and abs(f.CenterOfMass.z-z)<1e-5]
                    faces=[f for f in ob.Faces if type(f.Surface).__name__=='Plane' and abs(abs(f.Surface.Axis.z)-1)<1e-6 and abs(f.CenterOfMass.z-z)<1e-5]
                    for rf in ringfaces:
                        for of in faces:
                            area=rf.common(of).Area
                            if area>.001:ring['axial_stops'].setdefault(str(sign),[]).append({'owner':other,'area_mm2':area})
            d['rings'][side]=ring
        rows.append(d)
    return rows
def main():
    source,out=map(Path,sys.argv[1:3]);out.mkdir(parents=True,exist_ok=True)
    man=read(source/'design_manifest.json');rs=read(source/'rotational_support.json');shapes=objects(source/'assembly.step');native=objects(source/'assembly.FCStd');records=[];diff=[]
    from envelope_check import check_shape
    for id,s in shapes.items():
        solid=s.Solids[0];I=solid.MatrixOfInertia;d=dict(instance_id=id,volume_mm3=s.Volume,center_mm=list(volume_centroid(s)),bbox_mm=box(s),inertia_com_mm5=[[getattr(I,'A%d%d'%(i,j))for j in [1,2,3]]for i in [1,2,3]],faces=[surface(f,i)for i,f in enumerate(s.Faces,1)],envelope=radial_upper(s,[0,0]),envelope_limit=check_shape(s))
        from turned_dimensions import measure as measure_turned
        from countersunk_dimensions import measure as measure_countersunk
        d.update(turned_dimensions=measure_turned(s),countersunk_dimensions=measure_countersunk(s))
        (out/'parts').mkdir(exist_ok=True);s.exportStep(str(out/'parts'/f'{id}.step'));s.exportBrep(str(out/'parts'/f'{id}.brep'))
        from cad_copy import immutable_mesh
        mesh=immutable_mesh(s,LinearDeflection=.02,AngularDeflection=.1,Relative=False);mesh.write(str(out/'parts'/f'{id}.stl'))
        records.append(d)
        ns=native.get(id)
        if ns is None:diff.append({'id':id,'missing_native':True})
        elif abs(ns.Volume-s.Volume)>max(1e-4,s.Volume*2e-6) or (volume_centroid(ns)-volume_centroid(s)).Length>1e-4:diff.append({'id':id,'volume_delta':ns.Volume-s.Volume,'com_delta_mm':(volume_centroid(ns)-volume_centroid(s)).Length})
    write(out/'inventory.json',{'parts':records,'source_sha256':sha(source/'assembly.step')});write(out/'correspondence.json',{'pass':not diff and set(native)==set(shapes),'differences':diff,'step_hash':sha(source/'assembly.step'),'native_hash':sha(source/'assembly.FCStd')})
    # Raw interpretation requires geometry, not canonical downstream declarations.
    if '--inventory-only' in sys.argv[3:]:
        print(json.dumps({'parts':len(records),'inventory_only':True}));return
    from fixture_inputs import load as load_fixtures
    _,fixture_inventory=load_fixtures(source,out,set(shapes))
    write(out/'fixture_inventory.json',fixture_inventory)
    write(out/'gears.json',gear_measurements(man,shapes,rs.get('bearings',[])))
    fits=read(source/'fit_table.json');measured_fits=fit_measurements(fits.get('records',fits.get('interfaces',[])),shapes)
    write(out/'fits.json',measured_fits)
    from retention_geometry import audit as audit_retention
    write(out/'retention_contacts.json',audit_retention(rs.get('rigid_groups',{}),measured_fits,shapes))
    write(out/'bearings.json',bearing_measurements(rs,shapes))
    from bearing_envelopes import audit as audit_protected_envelope
    write(out/'bearing_envelopes.json',{'bearings':[audit_protected_envelope(b,shapes) for b in rs.get('bearings',[])]})
    edges=[]
    for e in man.get('edges',[]):
        a,b=e['a'],e['b'];r=dict(e)
        if a in shapes and b in shapes:
            refs=[]
            for ref in e.get('faces',[]):
                try:
                    name,face=ref.rsplit(':Face',1);refs.append(shapes[name].Faces[int(face)-1])
                except (ValueError,KeyError,IndexError):pass
            r['distance_mm']=refs[0].distToShape(refs[1])[0] if len(refs)==2 else None
            r['method']='Referenced interface face distance; tooth contact verified by sections, not a costly whole-gear Boolean'
        else:r['error']='Missing occurrence'
        edges.append(r)
    write(out/'edges.json',edges)
    from joint_contacts import audit
    interface_file=source/'structural_interfaces.json'
    connections=read(interface_file).get('connections',[])if interface_file.exists()else man.get('edges',[])
    write(out/'joint_contacts.json',audit(connections,shapes))
    print(json.dumps({'parts':len(records),'native_step_match':not diff,'geometry_output':str(out)}))
if __name__=='__main__':main()
