"""Bounded prospective annular press-fit model; never a CAD repair.

The submitted shapes remain unchanged. Only an independently measured elastic
interference corridor is removed from a temporary collision obstacle, after
checking applicability of the published nominal annular model. Other collisions
remain failures. Tool/load-path and force-capacity certificates are independent.
"""
import math
from common import ROOT,read,sha,finding
from tool_access import vector

RULE=ROOT/'rules/press_installation_v2_draft.json'


def press_suffix(path,axis):
    """Earliest contiguous axial inward suffix; preceding travel stays rigid.

    Coordinates are relative to the final pose. This is an evaluator inference
    from the path, not a submitted exemption or a change to its geometry.
    """
    if not vector(axis) or abs(math.hypot(*axis)-1)>1e-7 or not isinstance(path,(list,tuple)) or len(path)<2 or not all(vector(p) for p in path):return None
    if math.hypot(*path[-1])>1e-7:return None
    start=len(path)-1;previous=0.
    for index in range(len(path)-2,-1,-1):
        p=path[index];projection=sum(x*y for x,y in zip(p,axis))
        lateral=math.hypot(*(p[k]-axis[k]*projection for k in range(3)))
        if lateral>1e-7 or projection<previous-1e-7:break
        start=index;previous=projection
    return start if start<len(path)-1 and previous>1e-7 else None


def operations(plan,sequence,parts,metadata,fit_result):
    """Bind conditional certificates to measured endpoints and tracked poses."""
    steps={s['operation']:s for s in sequence.get('steps',[])};checks=[]
    for fit in fit_result.get('interfaces',[]):
        measured=fit.get('measured',{});declared=measured.get('submitted',{})
        if measured.get('diametral_clearance_mm',0)>=-1e-5:continue
        receiver=declared.get('hole_occurrence');male=declared.get('shaft_occurrence')
        for op in plan.get('operations',[]):
            if op.get('instances')!=[male] or op.get('action') not in ['place','insert_install']:continue
            step=steps.get(op.get('id'),{});before=step.get('before',{});path=op.get('translation_path',[])
            context=dict(operation=op.get('id'),interface_id=fit.get('interface_id'),receiver=receiver,male=male)
            if fit.get('status')!='PASS' or step.get('path_valid') is not True or receiver not in before or before[receiver] is None or receiver not in parts or male not in parts:
                result=finding(False,'Passing fit screen and known stationary receiver pose required')
            elif {'INSERT','FASTENER'} & set(metadata.get(male,{}).get('roles',[])) or op.get('action')=='insert_install':
                result=finding(False,'Threaded insert/fastener installation requires its own process adapter; annular press deformation cannot substitute')
            elif declared.get('manufactured_diameter_intervals_mm') is not None:
                result=finding(False,'Declared manufactured diameter intervals require a validated interval installation adapter; exact nominal CAD cannot substitute')
            elif math.dist(path[-1],before[receiver])>1e-7:
                result=finding(False,'Press operation does not finish at the measured relative interface pose')
            else:
                relative=[[v[k]-path[-1][k] for k in range(3)] for v in path]
                # Last nonzero waypoint proposes the insertion direction. Actual
                # cylinders/chamfer and an exterior start independently verify it.
                start=next((p for p in reversed(relative[:-1]) if math.hypot(*p)>1e-7),[0,0,0]);length=math.hypot(*start)
                if length<1e-7:result=finding(False,'A nonzero external approach stroke is required')
                else:result=audit(parts[receiver],parts[male],[x/length for x in start],relative,
                                  {'receiver':metadata.get(receiver,{}).get('material'),'male':metadata.get(male,{}).get('material')})
            checks.append(dict(context,**result))
    return dict(operations=checks,scope='Only single-male insertion into a stationary receiver; geometry/force envelope conditional on independent actuation and holding. Not complete installation.')


def force_screen(a,b,r,length,chamfer_length):
    """Nominal pressure plus conservative friction/entry-force envelope.

Plane stress: u(a)/a=p/E*((b²+a²)/(b²-a²)+nu). Rigid male
radius r supplies u(a)=r-a. Full pressure over all possible land contact
and the entire entry chamfer overbounds this model's partially engaged load.
"""
    values=[a,b,r,length,chamfer_length]
    if any(not isinstance(x,(int,float)) or isinstance(x,bool) or not math.isfinite(x) for x in values) or not (b>r>a>0 and length>0 and chamfer_length>=.16-1e-7):
        return finding(False,'Finite positive annular interference dimensions and measured entry length required')
    rule=read(RULE);material=read(ROOT/'rules/materials.json')['PLA'];mu=rule['friction_coefficient']
    factor=(b*b+a*a)/(b*b-a*a);strain=(r-a)/a
    pressure=material['E_MPa']*strain/(factor+material['nu']);hoop=pressure*factor
    land_friction=mu*pressure*2*math.pi*r*length
    # Axial projection of conical normal traction is its annular projected area.
    entry_normal=pressure*math.pi*(r*r-a*a)
    # Full-pressure friction over the entire chamfer is an upper envelope within
    # this nominal model; contact actually ends at radius r and varies in pressure.
    entry_friction=mu*pressure*2*math.pi*r*chamfer_length
    return dict(**finding(hoop<=material['tension_MPa'],'Nominal annular PLA installation stress within fixed allowable' if hoop<=material['tension_MPa'] else 'Nominal annular PLA installation stress exceeds fixed allowable',hoop>material['tension_MPa']),
                pressure_MPa=pressure,hoop_MPa=hoop,allowable_MPa=material['tension_MPa'],radial_strain=strain,
                force_upper_N=land_friction+entry_normal+entry_friction,
                land_friction_N=land_friction,entry_normal_N=entry_normal,entry_friction_N=entry_friction,
                rule_version=rule['version'],rule_sha256=sha(RULE),friction_coefficient=mu,
                scope=rule['model'],excluded=rule['excluded'])


def audit(receiver,male,axis,path,materials):
    """Geometry/path/strain audit only. No submitted force claim becomes PASS."""
    import FreeCAD as A
    import Part
    from translation_contacts import interval
    from assembly import path_check
    if not isinstance(materials,dict) or not (materials.get('receiver')=='PLA' and materials.get('male') in ['steel','aluminum','brass']):
        return finding(False,'Annular adapter requires PLA receiver and rigid-metal male under the benchmark model')
    if not vector(axis) or math.hypot(*axis)<1e-12 or not isinstance(path,list) or len(path)<2 or not all(vector(p) for p in path):
        return finding(False,'Finite axis and continuous translation offsets required')
    axis=A.Vector(*axis);axis.normalize()
    if math.dist(path[-1],[0,0,0])>1e-7:
        return finding(False,'Press path must terminate at the measured relative final pose')
    start_index=press_suffix(path,list(axis))
    if start_index is None:
        return finding(False,'A nonzero monotone axial insertion suffix is required')
    press_path=path[start_index:];approach_path=path[:start_index+1]
    projections=[A.Vector(*p).dot(axis) for p in press_path]
    def full(face):
        lo,hi=interval(face,axis)
        return hi>lo+1e-7 and abs(face.Area-2*math.pi*face.Surface.Radius*(hi-lo))<1e-6
    holes=[(i,f) for i,f in enumerate(receiver.Faces,1) if type(f.Surface).__name__=='Cylinder' and f.Orientation=='Reversed' and abs(abs(f.Surface.Axis.dot(axis))-1)<1e-7 and full(f)]
    outs=[(i,f) for i,f in enumerate(receiver.Faces,1) if type(f.Surface).__name__=='Cylinder' and f.Orientation=='Forward' and abs(abs(f.Surface.Axis.dot(axis))-1)<1e-7 and full(f)]
    males=[(i,f) for i,f in enumerate(male.Faces,1) if type(f.Surface).__name__=='Cylinder' and f.Orientation=='Forward' and abs(abs(f.Surface.Axis.dot(axis))-1)<1e-7 and full(f)]
    if len(holes)!=1 or len(outs)!=1 or len(males)!=1:
        return finding(False,'Unique full annular receiver and male cylindrical surfaces required')
    hi,hole=holes[0];oi,outer=outs[0];mi,shaft=males[0]
    if any((f.Surface.Center-hole.Surface.Center).cross(axis).Length>1e-7 for f in [outer,shaft]):
        return finding(False,'Measured press axes are not coaxial',True)
    a=hole.Surface.Radius;b=outer.Surface.Radius;r=shaft.Surface.Radius
    low,land_top=interval(hole,axis);bottom,top=interval(outer,axis);ml,mh=interval(shaft,axis)
    if not b>r>a or abs(bottom-low)>1e-7 or top-land_top<.16-1e-7:
        return finding(False,'Positive interference, full receiver land and entry-side relief are not established')
    center=hole.Surface.Center-axis*hole.Surface.Center.dot(axis)
    cones=[(i,f) for i,f in enumerate(receiver.Faces,1) if type(f.Surface).__name__=='Cone' and f.Orientation=='Reversed']
    if len(cones)!=1:return finding(False,'One actual coaxial receiving chamfer required for this adapter')
    ci,cone=cones[0];cl,ch=interval(cone,axis)
    if abs(cl-land_top)>1e-7 or abs(ch-top)>1e-7 or abs(abs(cone.Surface.Axis.dot(axis))-1)>1e-7 or (cone.Surface.Apex-center).cross(axis).Length>1e-7:
        return finding(False,'Entry chamfer must adjoin the top end of the actual cylindrical land')
    opening=a+math.tan(abs(cone.Surface.SemiAngle))*(top-land_top)
    if opening<r+1e-7 or opening>=b:
        return finding(False,'Measured chamfer does not provide positive initial clearance for the male',True,
                       opening_radius_mm=opening,male_radius_mm=r)
    nominal=Part.makeCylinder(b,top-bottom,center+axis*bottom,axis).cut(Part.makeCylinder(a,top-bottom,center+axis*bottom,axis))
    nominal=nominal.cut(Part.makeCone(a,opening,top-land_top,center+axis*land_top,axis))
    residual=receiver.cut(nominal).Volume+nominal.cut(receiver).Volume
    if residual>max(1e-7,receiver.Volume*1e-9):
        return finding(False,'Receiver differs from the measured annular/chamfer model; stress/force applicability is unavailable',residual_mm3=residual)
    if interval(male,axis)[0]+projections[0]<top+1e-7:
        return finding(False,'Initial male pose is not beyond the measured entry opening')
    approach=path_check(male,receiver,approach_path,max_nodes=128) if start_index else finding(True,'No separate approach segment')
    if approach['status']!='PASS':
        return dict(**finding(False,'Pre-insertion approach is not certified against the unmodified receiver',approach['finding_code']=='demonstrated_failure'),
                    approach_path=approach,press_start_index=start_index)
    overlap=min(mh,land_top)-max(ml,low)
    if overlap<=1e-7:return finding(False,'No positive final cylindrical engagement')
    maximum_land=min(mh-ml,land_top-low)
    screen=force_screen(a,b,r,maximum_land,top-land_top)
    if screen['status']!='PASS':return dict(screen,measured_faces=[hi,oi,mi,ci])
    # This analytic region is a bounded model of elastic bore expansion, not a
    # modification of the submitted receiver or a waiver for arbitrary overlap.
    corridor=Part.makeCylinder(r,top-low,center+axis*low,axis).cut(Part.makeCylinder(a,top-low,center+axis*low,axis))
    rigid_obstacle=receiver.cut(corridor)
    male_low,male_high=interval(male,axis)
    envelope=Part.makeCylinder(r,male_high-male_low,center+axis*male_low,axis)
    outside_shape=male.cut(envelope);outside=outside_shape.Volume
    swept=Part.makeCylinder(r,male_high-male_low+max(projections)-min(projections),
                            center+axis*(male_low+min(projections)),axis)
    interference=swept.common(rigid_obstacle).Volume
    # A shaft shoulder/head may lie outside the cylindrical land envelope while
    # remaining strictly beyond the receiver's complete axial extent throughout
    # insertion. Bound that actual remainder separately; do not waive a shoulder
    # that enters the receiver or rely on finite path samples at sliding contact.
    remainder_low=interval(outside_shape,axis)[0]+min(projections) if outside>1e-8 else None
    remainder_clear=outside<=1e-8 or remainder_low>top+1e-7
    if remainder_clear and interference<=1e-8:
        clearance=finding(True,'Continuous cylindrical land envelope with independently separated outside remainder',
                          body_outside_envelope_mm3=outside,swept_interference_mm3=interference,
                          outside_remainder_min_axial_mm=remainder_low,receiver_max_axial_mm=top)
    else:clearance=path_check(male,rigid_obstacle,press_path,max_nodes=128)
    return dict(**finding(clearance['status']=='PASS','Continuous press travel within the independently measured nominal elastic corridor',clearance['finding_code']=='demonstrated_failure'),
                force_screen=screen,path=clearance,approach_path=approach,press_start_index=start_index,
                measured_press_path_mm=press_path,measured_faces=[hi,oi,mi,ci],
                hole_radius_mm=a,male_radius_mm=r,outer_radius_mm=b,maximum_land_mm=maximum_land,final_land_mm=overlap,
                corridor_volume_mm3=corridor.Volume,receiver_volume_mm3=receiver.Volume,
                entry_axis=list(axis),force_line_point_mm=list(center+axis*low),
                full_installation_certified=False,
                pending=['Independent press tool geometry/capacity and direct force application','Fixture reaction/holding and other present-body path clearance'],
                scope='Conditional geometry/strain/force envelope only; submitted CAD is unchanged')
