"""Measured contact and bounded wrench capacity for a prospective assembly tool.

This module certifies local grasp geometry/load capacity only. Its complete tool
envelope must still traverse entry, closing, handling, opening and withdrawal.
"""
import numpy as np
from scipy.optimize import linprog
from common import ROOT,read,sha,finding,DENSITIES
from load_reactions import wrench

RULE=ROOT/'rules/gripper_v2_draft.json'


def capacity(cells,reference,load,pressure_limit,shear_limit):
    """Cells/loads must be evaluator-measured, never designer certificates."""
    rule=read(RULE);mu=rule['friction_coefficient'];columns=[];owners=[];cell_ids=[]
    reference=np.asarray(reference,float);load=np.asarray(load,float)
    if reference.shape!=(3,) or load.shape!=(6,) or not np.isfinite(reference).all() or not np.isfinite(load).all():
        return finding(False,'Finite reference and complete applied wrench required')
    if not cells or {c.get('jaw') for c in cells}!={-1,1}:
        return finding(False,'Both independently measured opposed jaw contacts are required')
    if not all(np.isfinite(x) and x>0 for x in [pressure_limit,shear_limit]):
        return finding(False,'Finite positive material contact allowables required')
    try:
        for k,c in enumerate(cells):
            n=np.asarray(c['inward_normal'],float);u=np.asarray(c['tangent_u'],float);v=np.asarray(c['tangent_v'],float)
            if any(x.shape!=(3,) or not np.isfinite(x).all() for x in [n,u,v]) or not np.allclose(np.array([n,u,v])@np.array([n,u,v]).T,np.eye(3),atol=1e-7,rtol=0):
                raise ValueError('Contact basis must be orthonormal')
            if not np.isfinite(c['area_mm2']) or c['area_mm2']<=0:raise ValueError('Positive measured cell area required')
            for tangent in [u,-u,v,-v]:
                columns.append(wrench(n+mu*tangent,c['point_mm'],reference));owners.append(c['jaw']);cell_ids.append(k)
    except (ValueError,KeyError,TypeError) as error:return finding(False,'Invalid measured grasp: '+str(error))
    B=np.array(columns).T;constraints=[];limits=[]
    for jaw in [-1,1]:
        constraints.append([float(j==jaw) for j in owners]);limits.append(rule['normal_force_per_jaw_N'])
    # Constant pressure/traction per measured rectangular cell, not concentrated
    # forces at arbitrarily selected vertices. The friction diamond is inside the
    # circular Coulomb cone and therefore cannot overestimate its shear capacity.
    for k,c in enumerate(cells):
        constraints.append([float(i==k) for i in cell_ids]);limits.append(c['area_mm2']*min(pressure_limit,shear_limit/mu))
    scale=max(1.,max(float(np.linalg.norm(np.asarray(c['point_mm'])-reference)) for c in cells))
    weights=np.array([1,1,1,1/scale,1/scale,1/scale]);base=rule['load_factor']*load
    cases=[('factored_load',base)]
    basis=[np.asarray(cells[0][name],float) for name in ['inward_normal','tangent_u','tangent_v']]
    for dof in range(6):
        for sign in [-1,1]:
            delta=np.zeros(6);start=0 if dof<3 else 3
            delta[start:start+3]=sign*basis[dof%3]*rule['perturbation_force_N' if dof<3 else 'perturbation_moment_Nmm']
            cases.append(('perturbation_%s_%s'%(dof,sign),base+delta))
    results=[]
    for name,target in cases:
        solved=linprog(np.ones(B.shape[1]),A_ub=np.array(constraints),b_ub=limits,
            A_eq=B*weights[:,None],b_eq=-target*weights,bounds=(0,None),method='highs')
        if not solved.success:
            return dict(**finding(False,'Measured jaw contacts do not certify the required factored wrench and perturbation margin'),
                failed_case=name,required_wrench_N_Nmm=target.tolist(),load_factor=rule['load_factor'],solver_status=int(solved.status),
                required_force_N=float(np.linalg.norm(target[:3])),required_moment_Nmm=float(np.linalg.norm(target[3:])),
                normal_force_per_jaw_limit_N=rule['normal_force_per_jaw_N'],friction_coefficient=mu,
                pressure_limit_MPa=pressure_limit,shear_limit_MPa=shear_limit)
        residual=B@solved.x+target;bound_error=float(max(np.array(constraints)@solved.x-np.array(limits)))
        if np.max(np.abs(residual*weights))>1e-7*max(1.,np.max(abs(target*weights))) or min(solved.x)<-1e-9 or bound_error>1e-7:
            return finding(False,'Grasp solution violates the independent equilibrium/capacity residual check')
        results.append(dict(case=name,wrench_N_Nmm=target.tolist(),residual_N_Nmm=residual.tolist(),
            jaw_normal_forces_N={str(j):float(sum(x for x,o in zip(solved.x,owners) if o==j)) for j in [-1,1]},
            cell_normal_forces_N=[float(sum(x for x,i in zip(solved.x,cell_ids) if i==k)) for k in range(len(cells))]))
    return dict(**finding(True,'Measured planar pads support the factored wrench with bounded friction, normal force and local contact stress'),
        load_cases=results,load_factor=rule['load_factor'],normal_force_per_jaw_limit_N=rule['normal_force_per_jaw_N'],
        pressure_limit_MPa=pressure_limit,shear_limit_MPa=shear_limit,
        rule_version=rule['version'],rule_sha256=sha(RULE),excluded=rule['excluded'],
        scope='Quasistatic nominal rigid-workpiece grasp model only; tool lifecycle and whole-workpiece stress are not established')


def geometry(body,proposal):
    import FreeCAD as A
    import Part
    from assembly_environment import frame_matrix
    rule=read(RULE)
    try:
        if not isinstance(proposal,dict) or set(proposal)!={'frame','width_mm'}:raise ValueError('Grasp requires only a frame and proposed width_mm')
        origin,R=frame_matrix(proposal['frame']);width=proposal['width_mm']
        if isinstance(width,bool) or not isinstance(width,(int,float)) or not np.isfinite(width) or not rule['minimum_width_mm']<=width<=rule['maximum_width_mm']:
            raise ValueError('Proposed jaw width is outside the fixed tool range')
    except (ValueError,TypeError) as error:return {},finding(False,str(error))
    matrix=A.Matrix()
    for i in range(3):
        for j in range(3):setattr(matrix,'A%d%d'%(i+1,j+1),float(R[i,j]))
    pose=A.Placement(A.Vector(*origin),A.Rotation(matrix))
    def placed(shape):shape.Placement=pose.multiply(shape.Placement);return shape
    w=rule['pad_width_mm'];h=rule['pad_height_mm'];thickness=rule['jaw_thickness_mm'];back=rule['jaw_back_height_mm'];stroke=rule['opening_stroke_per_jaw_mm']
    jaws={};pads={};cells=[];patches=[]
    for sign in [-1,1]:
        x=sign*width/2
        jaws[sign]=placed(Part.makeBox(thickness,w,back+h/2,A.Vector(x if sign>0 else x-thickness,-w/2,-h/2)))
        vertices=[A.Vector(x,y,z) for y,z in [(-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2),(-w/2,-h/2)]]
        pad=placed(Part.Face(Part.makePolygon(vertices)));pads[sign]=pad
        matches=[]
        for i,face in enumerate(body.Faces,1):
            if type(face.Surface).__name__!='Plane':continue
            normal=np.array(list(face.normalAt(*face.Surface.parameter(face.CenterOfMass))))
            if np.dot(normal,sign*R[:,0])<1-1e-7:continue
            common=face.common(pad)
            if abs(common.Area-w*h)<=1e-7 and pad.cut(face).Area<=1e-7:matches.append(i)
        if len(matches)!=1:return {},finding(False,'A complete actual planar target face must seat each fixed-size jaw pad',jaw=sign,measured_candidates=matches,required_area_mm2=w*h)
        patches.append(dict(jaw=sign,body_face=matches[0],area_mm2=w*h))
        for y in [-w/4,w/4]:
            for z in [-h/4,h/4]:
                cells.append(dict(jaw=sign,point_mm=(origin+R@np.array([x,y,z])).tolist(),area_mm2=w*h/4,
                    inward_normal=(-sign*R[:,0]).tolist(),tangent_u=R[:,1].tolist(),tangent_v=R[:,2].tolist()))
    bridge=placed(Part.makeBox(width+2*(thickness+stroke),w,rule['bridge_thickness_mm'],A.Vector(-width/2-thickness-stroke,-w/2,back)))
    closed=Part.makeCompound([*jaws.values(),bridge])
    overlap=closed.common(body).Volume
    if overlap>1e-6:return {},finding(False,'Fixed gripper envelope intersects the target away from its contact surfaces',True,common_volume_mm3=overlap)
    geometry=dict(jaws=jaws,bridge=bridge,closed=closed,pads=pads,closing_axis=R[:,0].tolist(),cells=cells)
    result=dict(**finding(True,'Complete measured opposed pad contacts and noninterfering closed tool envelope'),
        contact_patches=patches,cells=cells,rule_version=rule['version'],rule_sha256=sha(RULE))
    return geometry,result


def audit(body,proposal,material,gravity,load_members=None,load_materials=None):
    from cad import volume_centroid
    if len(body.Solids)!=1 or body.Volume<=1e-9 or material not in DENSITIES:
        return finding(False,'Single measured solid and supported material required for this grasp adapter')
    shapes,measured=geometry(body,proposal)
    if measured['status']!='PASS':return measured
    g=np.asarray(gravity,float)
    if g.shape!=(3,) or not np.isfinite(g).all() or np.linalg.norm(g)<1e-12:return finding(False,'Finite benchmark gravity direction required')
    members=load_members if load_members is not None else {'target':body}
    materials=load_materials if load_members is not None else {'target':material}
    if not members or not isinstance(materials,dict):return finding(False,'Measured moving members and their material inventory required')
    masses={};centers={}
    for identity,member in members.items():
        if len(member.Solids)!=1 or member.Volume<=1e-9 or materials.get(identity) not in DENSITIES:
            return finding(False,'Every moving member requires actual solid geometry and a supported material',instance_id=identity)
        masses[identity]=member.Volume*DENSITIES[materials[identity]]
        centers[identity]=np.asarray(list(volume_centroid(member)))
    mass=sum(masses.values());center=(sum(masses[i]*centers[i] for i in members)/mass).tolist();g=g/np.linalg.norm(g)
    acceleration=read(ROOT/'rules/load_reactions_v2_draft.json')['gravity_m_s2']
    load=np.concatenate((g*mass*acceleration/1000,np.zeros(3)))
    properties=read(ROOT/'rules/materials.json')[material]
    pressure=properties.get('compression_MPa',properties.get('von_mises_MPa'))
    shear=properties.get('shear_MPa',properties.get('von_mises_MPa',0)/np.sqrt(3))
    held=capacity(shapes['cells'],center,load,pressure,shear)
    return dict(**finding(held['status']=='PASS','Measured nominal grasp geometry and gravity-load capacity' if held['status']=='PASS' else 'Total moving load is not certified by the measured bounded grasp'),
        geometry=measured,capacity=held,mass_g=mass,member_masses_g=masses,center_of_mass_mm=center,
        full_grasp_certified=False,pending=['Continuous tool entry, jaw closing, loaded travel, opening and withdrawal'] if held['status']=='PASS' else [],
        scope='Conditional measured gravity load; multibody retention must be independently established before using combined member mass. No installation force included')
