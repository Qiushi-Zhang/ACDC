"""Load-specific two-body transfer through measured planar compression cells.

This sufficient finite-pressure model has no adhesive, friction, thread or rigid-
group assumption. The holder boundary is conditional, never implicit grounding.
No whole-body strength, initial/released support or installation is certified.
"""
import numpy as np
from common import ROOT,read,sha,finding,DENSITIES
from load_reactions import solve,wrench
RULE=ROOT/'rules/contact_transfer_v2_draft.json'


def audit(loaded,holder,parts,materials,gravity,actions,fraction=1.):
    import Part
    from cad import volume_centroid
    if loaded==holder or any(i not in parts for i in [loaded,holder]):
        return finding(False,'Two distinct measured load-path bodies required')
    if fraction not in (0.,1.) or not isinstance(actions,list):
        return finding(False,'Evaluator-derived actions at an operation endpoint required')
    rule=read(ROOT/'rules/gripper_v2_draft.json');factor=rule['load_factor']
    contact_rule=read(RULE)
    material_rule=read(ROOT/'rules/materials.json')
    try:
        g=np.asarray(gravity,float)
        if g.shape!=(3,) or not np.isfinite(g).all() or np.linalg.norm(g)<1e-12:raise ValueError('Finite nonzero gravity required')
        g=g/np.linalg.norm(g);allowables=[]
        for identity in [loaded,holder]:
            if len(parts[identity].Solids)!=1 or parts[identity].Volume<=1e-9 or materials.get(identity) not in DENSITIES:
                raise ValueError('Each endpoint needs one actual solid and a supported material')
            props=material_rule[materials[identity]];value=props.get('compression_MPa',props.get('von_mises_MPa'))
            if value is None or not np.isfinite(value) or value<=0:raise ValueError('Finite compressive allowable required for both bodies')
            allowables.append(value)
        origins={i:list(volume_centroid(parts[i])) for i in [loaded,holder]}
        mass=parts[loaded].Volume*DENSITIES[materials[loaded]]
        acceleration=read(ROOT/'rules/load_reactions_v2_draft.json')['gravity_m_s2']
        load=np.concatenate((g*mass*acceleration/1000,np.zeros(3)))
        for row in actions:load+=fraction*wrench(row['force_N'],row['point_mm'],origins[loaded],row.get('moment_Nmm',[0,0,0]))
    except (ValueError,KeyError,TypeError) as error:return finding(False,'Invalid finite-contact load path: '+str(error))
    a,b=parts[loaded],parts[holder];cells=[];contacts=[];limits=[];pressure=min(allowables)
    if a.common(b).Volume>1e-6:
        return finding(False,'Intersecting bodies cannot establish this nonpenetrating contact transfer',bodies=[loaded,holder])
    if a.distToShape(b)[0]>1e-7:
        return finding(False,'Loaded body and proposed holder body have no actual contact',bodies=[loaded,holder])
    for ai,af in enumerate(a.Faces,1):
        if type(af.Surface).__name__!='Plane':continue
        normal=af.normalAt(*af.Surface.parameter(af.CenterOfMass))
        for bi,bf in enumerate(b.Faces,1):
            if type(bf.Surface).__name__!='Plane':continue
            other=bf.normalAt(*bf.Surface.parameter(bf.CenterOfMass))
            if normal.dot(other)>-1+1e-7:continue
            patch=af.common(bf)
            if patch.Area<=1e-6:continue
            for face in patch.Faces:
                vertices,triangles=face.tessellate(contact_rule['measurement_tessellation_deflection_mm'])
                refined=[]
                for triangle in triangles:
                    p,q,r=[vertices[i] for i in triangle]
                    pq=(p+q)*.5;qr=(q+r)*.5;rp=(r+p)*.5
                    refined.extend([[p,pq,rp],[pq,q,qr],[rp,qr,r],[pq,qr,rp]])
                for points in refined:
                    if (points[1]-points[0]).cross(points[2]-points[0]).Length<1e-9:continue
                    cell=Part.Face(Part.makePolygon(points+[points[0]]))
                    # Keep only full positive-area triangles proved inside the
                    # actual trimmed contact. Chords across holes are rejected.
                    if cell.Area<=1e-8 or cell.cut(face).Area>1e-9:continue
                    area=cell.Area;point=list(cell.CenterOfMass)
                    cells.append(dict(faces=[ai,bi],point_mm=point,area_mm2=area))
                    contacts.append(dict(a=loaded,b=holder,point_mm=point,normal=list(normal)))
                    limits.append(area*pressure)
                    if len(cells)>contact_rule['maximum_contact_cells']:return finding(False,'Finite contact transfer exceeds the bounded measured-cell allowance')
    result=solve(origins,contacts,{holder},{loaded:factor*load},force_limits=limits)
    passed=result['status']=='PASS'
    # Uniform normal traction on each triangle has this exact centroid resultant.
    # Divide by the common factor when passing nominal reactions to a grip model
    # which independently applies the SAME factor to the total holder wrench.
    transferred=[dict(force_N=(np.asarray(r['normal'])*r['normal_force_N']/factor).tolist(),
                      point_mm=r['point_mm'],moment_Nmm=[0.,0.,0.]) for r in result.get('reactions',[])]
    return dict(**finding(passed,'Measured finite-area compression cells transfer the specified factored wrench' if passed else
                          'Measured planar compression contacts do not establish this load transfer'),
                loaded_body=loaded,holder_body=holder,operation_load_fraction=fraction,
                conditional_contact_transfer_certified=passed,installation_holding_certified=False,
                contact_cells=cells,compression_limit_MPa=pressure,load_factor=factor,
                local_applied_wrench_N_Nmm=load.tolist(),equilibrium=result,
                nominal_actions_on_holder=transferred,scope=__doc__,rule_version=contact_rule['version'],rule_sha256=sha(RULE),
                materials_sha256=sha(ROOT/'rules/materials.json'),gripper_rule_sha256=sha(ROOT/'rules/gripper_v2_draft.json'))


def held_pair(loaded,holder,parts,materials,gravity,grasp,actions,holder_actions=()):
    """Check both load endpoints against a measured holder and its own actions."""
    from loaded_grasp import audit as grip
    endpoints=[]
    for fraction in [0.,1.]:
        transfer=audit(loaded,holder,parts,materials,gravity,actions,fraction)
        local=None
        if transfer.get('conditional_contact_transfer_certified') is True:
            nominal=list(transfer['nominal_actions_on_holder'])
            try:
                nominal += [dict(force_N=(fraction*np.asarray(r['force_N'],float)).tolist(),point_mm=r['point_mm'],
                    moment_Nmm=(fraction*np.asarray(r.get('moment_Nmm',[0,0,0]),float)).tolist()) for r in holder_actions]
            except (ValueError,TypeError,KeyError) as error:return finding(False,'Invalid evaluator holder load: '+str(error))
            local=grip(holder,parts,materials,gravity,grasp,nominal)
        endpoints.append(dict(operation_load_fraction=fraction,transfer=transfer,holder=local))
    passed=all(e['transfer'].get('conditional_contact_transfer_certified') is True and
               (e['holder'] or {}).get('local_stationary_holding_certified') is True for e in endpoints)
    return dict(**finding(passed,'Measured two-body contact transfer and stationary holder support the operation interval' if passed else
                          'Two-body contact transfer or the receiving holder is not established'),
                loaded_body=loaded,holder_body=holder,local_held_pair_certified=passed,endpoints=endpoints,
                installation_holding_certified=False,
                scope='Two-body load-specific nominal contact and stationary grip only; endpoint convexity covers intermediate operation load. Other loaded bodies, simultaneous tools, body stress and before/after support remain separate.')
