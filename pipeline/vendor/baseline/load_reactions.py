"""Conditional rigid, frictionless static equilibrium at measured CAD contacts.

Nonnegative normal reactions may balance a particular load even when form closure
is absent. This is neither a fixture strength check nor a moving-grasp certificate.
All loads are evaluator-derived; this module is not a submission certificate API.
"""
import numpy as np
from scipy.optimize import linprog
from common import finding,ROOT,read,sha

RULE=ROOT/'rules/load_reactions_v2_draft.json'


def wrench(force, point, origin, moment=(0,0,0)):
    """Transport a force/couple to a body reference without dropping local moment."""
    values=[np.asarray(x,float) for x in [force,point,origin,moment]]
    if any(x.shape!=(3,) or not np.isfinite(x).all() for x in values):
        raise ValueError('Force, application point, reference and couple must be finite 3-vectors')
    f,p,o,m=values
    return np.concatenate((f,m+np.cross(p-o,f)))


def solve(origins, contacts, grounded, loads, force_limits=None):
    """Loads are N/Nmm about origins; contact normals point outward from a."""
    fixed=set(grounded);free=sorted(set(origins)-fixed)
    if not fixed or not fixed<=set(origins) or not free:
        return finding(False,'Known external boundary and at least one unfixed body required')
    if len(origins)>48 or len(contacts)>4096:
        return finding(False,'Static reaction adapter exceeds 48 bodies or 4096 contact witnesses')
    if set(loads)!=set(free):
        return finding(False,'A complete evaluator-derived load wrench is required for every free body')
    if force_limits is not None and (len(force_limits)!=len(contacts) or any(
            isinstance(x,bool) or not isinstance(x,(int,float)) or not np.isfinite(x) or x<=0 for x in force_limits)):
        return finding(False,'Each bounded contact requires one finite positive normal-force limit')
    try:
        origins={i:np.asarray(p,float) for i,p in origins.items()}
        loads={i:np.asarray(w,float) for i,w in loads.items()}
        if any(p.shape!=(3,) or not np.isfinite(p).all() for p in origins.values()):raise ValueError('Invalid body reference')
        if any(w.shape!=(6,) or not np.isfinite(w).all() for w in loads.values()):raise ValueError('Invalid applied wrench')
        indices={i:6*k for k,i in enumerate(free)};columns=[];measured=[];scale=1.
        for contact in contacts:
            a,b=contact['a'],contact['b'];p=np.asarray(contact['point_mm'],float);n=np.asarray(contact['normal'],float)
            if a==b or a not in origins or b not in origins:raise ValueError('Unknown/distinct contact endpoints required')
            if p.shape!=(3,) or n.shape!=(3,) or not np.isfinite(p).all() or not np.isfinite(n).all() or np.linalg.norm(n)<1e-12:
                raise ValueError('Finite contact point and nonzero normal required')
            n=n/np.linalg.norm(n);column=np.zeros(6*len(free))
            for identity,sign in [(a,-1),(b,1)]:
                if identity in indices:
                    start=indices[identity];column[start:start+6]=wrench(sign*n,p,origins[identity])
                    scale=max(scale,float(np.linalg.norm(p-origins[identity])))
            columns.append(column);measured.append(dict(a=a,b=b,point_mm=p.tolist(),normal=n.tolist()))
    except (ValueError,TypeError,KeyError) as error:
        return finding(False,'Invalid static reaction data: '+str(error))
    if not columns:return finding(False,'No measured compressive contact reactions are available')
    B=np.asarray(columns).T;target=-np.concatenate([loads[i] for i in free])
    weights=np.tile([1.,1.,1.,1/scale,1/scale,1/scale],len(free))
    result=linprog(np.ones(len(columns)),A_eq=B*weights[:,None],b_eq=target*weights,
                   bounds=(0,None) if force_limits is None else [(0,x) for x in force_limits],method='highs')
    if not result.success:
        return dict(**finding(False,'Measured frictionless contacts cannot certify equilibrium for this load case'),
                    solver_status=int(result.status),scope='Failure of this bounded contact model is not proof that no other fixture or friction model works')
    # Independently re-evaluate each local force AND moment balance in physical units.
    residual=(B@result.x-target).reshape((-1,6))
    force_error=float(np.max(np.abs(residual[:,:3])));moment_error=float(np.max(np.abs(residual[:,3:])))
    force_tolerance=1e-7*max(1.,float(np.max(np.abs(target.reshape((-1,6))[:,:3]))))
    moment_tolerance=1e-7*max(1.,scale,float(np.max(np.abs(target.reshape((-1,6))[:,3:]))))
    capacity_error=0. if force_limits is None else float(max(0.,np.max(result.x-np.asarray(force_limits))))
    verified=bool(min(result.x)>=-1e-9 and capacity_error<=1e-7 and force_error<=force_tolerance and moment_error<=moment_tolerance)
    return dict(**finding(verified,'Nonnegative measured contact reactions balance each body force and moment' if verified else 'Computed reaction residual exceeds the independent balance tolerance'),
                reactions=[dict(c,normal_force_N=float(max(0.,x))) for c,x in zip(measured,result.x)],
                body_residuals={i:residual[k].tolist() for k,i in enumerate(free)},
                maximum_force_residual_N=force_error,maximum_moment_residual_Nmm=moment_error,
                force_tolerance_N=force_tolerance,moment_tolerance_Nmm=moment_tolerance,
                contact_force_limits_N=force_limits,maximum_capacity_exceedance_N=capacity_error,
                fixture_strength_certified=False,
                scope='Nominal static equilibrium for the specified load only; no friction, strength, stability margin, actuator or moving-grasp claim')


def audit(shapes, grounded, materials, gravity, applied=None):
    """Measure actual contact patches, gravity masses and application moments."""
    from itertools import combinations
    import Part
    from cad import volume_centroid
    from common import DENSITIES
    fixed=set(grounded);free=set(shapes)-fixed;applied=applied or {}
    if not fixed or not fixed<=set(shapes) or not set(applied)<=free:
        return finding(False,'Load/support references must match the measured body inventory')
    if len(shapes)>48:return finding(False,'Static reaction adapter exceeds 48 bodies')
    g=np.asarray(gravity,float)
    if g.shape!=(3,) or not np.isfinite(g).all() or np.linalg.norm(g)<1e-12:
        return finding(False,'Finite nonzero benchmark gravity direction required')
    rule=read(RULE)
    g=g/np.linalg.norm(g);origins={};loads={};masses={};patches=[];contacts=[]
    for identity,s in shapes.items():
        origins[identity]=list(volume_centroid(s))
        if identity in free:
            if len(s.Solids)!=1 or s.Volume<=1e-9 or materials.get(identity) not in DENSITIES:
                return finding(False,'Known material and one measured solid required for each gravity load',instance_id=identity)
            masses[identity]=s.Volume*DENSITIES[materials[identity]]
            loads[identity]=np.concatenate((g*masses[identity]*rule['gravity_m_s2']/1000,np.zeros(3)))
            for load in applied.get(identity,[]):
                try:loads[identity]+=wrench(load['force_N'],load['point_mm'],origins[identity],load.get('moment_Nmm',[0,0,0]))
                except (ValueError,TypeError,KeyError) as error:return finding(False,'Invalid evaluator load: '+str(error))
    for a,b in combinations(sorted(shapes),2):
        if a in fixed and b in fixed:continue
        sa,sb=shapes[a],shapes[b]
        if sa.distToShape(sb)[0]>1e-7:continue
        if sa.common(sb).Volume>1e-6:return finding(False,'Overlapping interiors invalidate rigid contact reactions',bodies=[a,b])
        for ai,af in enumerate(sa.Faces,1):
            if type(af.Surface).__name__!='Plane':continue
            an=af.normalAt(*af.Surface.parameter(af.CenterOfMass))
            for bi,bf in enumerate(sb.Faces,1):
                if type(bf.Surface).__name__!='Plane':continue
                bn=bf.normalAt(*bf.Surface.parameter(bf.CenterOfMass))
                if an.dot(bn)>-1+1e-7:continue
                common=af.common(bf)
                if common.Area<=1e-6:continue
                points=[v.Point for v in common.Vertexes]
                for edge in common.Edges:points.extend(edge.discretize(Number=17))
                count=0;seen=set()
                for p in points:
                    key=tuple(round(x,9) for x in p)
                    if key in seen:continue
                    seen.add(key)
                    if max(af.distToShape(Part.Vertex(p))[0],bf.distToShape(Part.Vertex(p))[0])>1e-7:continue
                    contacts.append(dict(a=a,b=b,point_mm=list(p),normal=list(an)));count+=1
                patches.append(dict(a=a,b=b,faces=[ai,bi],area_mm2=common.Area,witness_count=count))
                if len(contacts)>4096:return finding(False,'Measured contact witnesses exceed the bounded 4096-contact adapter')
    result=solve(origins,contacts,fixed,loads)
    result.update(contact_patches=patches,member_masses_g=masses,
                  applied_wrenches={i:w.tolist() for i,w in loads.items()},reference_points_mm=origins,
                  rule_version=rule['version'],rule_sha256=sha(RULE),excluded=rule['excluded'])
    return result
