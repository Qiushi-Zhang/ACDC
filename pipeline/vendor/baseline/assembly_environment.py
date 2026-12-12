"""Explicit prospective external bench boundary; no submitted bodies become fixed."""
import numpy as np
from common import ROOT,read,finding,sha

RULE=ROOT/'rules/assembly_environment_v2_draft.json'

def frame_matrix(frame):
    if not isinstance(frame,dict) or set(frame)!={'origin_mm','x_axis','z_axis'}:
        raise ValueError('Workbench frame requires only origin_mm, x_axis and z_axis')
    from assembly_sequence import vector
    if not all(vector(frame[k]) for k in ['origin_mm','x_axis','z_axis']):
        raise ValueError('Workbench coordinates must be numeric finite 3-vectors')
    origin,x,z=[np.asarray(frame[k],float) for k in ['origin_mm','x_axis','z_axis']]
    if any(v.shape!=(3,) or not np.isfinite(v).all() for v in [origin,x,z]):
        raise ValueError('Workbench frame must contain finite 3-vectors')
    if abs(np.linalg.norm(x)-1)>1e-7 or abs(np.linalg.norm(z)-1)>1e-7 or abs(np.dot(x,z))>1e-7:
        raise ValueError('Workbench axes must be orthogonal unit vectors')
    # Remove only floating-point drift, not a substantive orientation defect.
    z=z/np.linalg.norm(z);x=x-z*np.dot(x,z);x=x/np.linalg.norm(x)
    return origin,np.column_stack((x,np.cross(z,x),z))

def build(plan,occupied_ids):
    import FreeCAD as A
    import Part
    rule=read(RULE)
    try:
        origin,rotation=frame_matrix(plan.get('workbench_frame'))
        identity=rule['bench_id']
        if identity in occupied_ids:raise ValueError('Submitted occurrence conflicts with the reserved external workbench identity')
        bench=Part.makeBox(rule['width_mm'],rule['depth_mm'],rule['thickness_mm'],
                           A.Vector(-rule['width_mm']/2,-rule['depth_mm']/2,-rule['thickness_mm']))
        matrix=A.Matrix()
        for i in range(3):
            for j in range(3):setattr(matrix,'A%d%d'%(i+1,j+1),float(rotation[i,j]))
        bench.Placement=A.Placement(A.Vector(*origin),A.Rotation(matrix))
        result=dict(**finding(True,'Explicit benchmark workbench geometry and external fixed boundary'),
                    boundary_id=identity,gravity_direction=(-rotation[:,2]).tolist(),rule_version=rule['version'],
                    rule_sha256=sha(RULE),frame=plan['workbench_frame'],excluded=rule['excluded'])
        return {identity:bench},result
    except (ValueError,TypeError) as error:
        return {},finding(False,str(error))

def stationary_state(shapes,boundary,gravity,gravity_only,mass_groups=None):
    """Conditional holding/rest at a known stationary pose, not a moving grasp."""
    from holding_geometry import audit as closure
    from gravity_rest import audit as rest,audit_group
    if not boundary or not set(boundary)<=set(shapes):
        return finding(False,'External bench boundary geometry is unavailable')
    bodies=set(shapes)-set(boundary)
    if not bodies:return finding(True,'No workpiece or temporary tooling is present')
    full=closure(shapes,boundary)
    if full['status']=='PASS':return dict(full,method='measured_nominal_form_closure')
    if 'overlapping interiors' in full.get('reason','').lower():return full
    if not gravity_only:
        return dict(**finding(False,'Operation holding is not established; gravity-only resting cannot certify tool forces or torque'),form_closure=full)
    supports={i:shapes[i] for i in boundary}
    mass_groups=mass_groups or {}
    checks={i:(audit_group(mass_groups[i]['members'],mass_groups[i]['materials'],supports,gravity)
               if i in mass_groups else rest(shapes[i],supports,gravity)) for i in sorted(bodies)}
    # Each body must independently rest on the bench in this bounded adapter.
    # Stacks require verified aggregate loads/ownership, not recursive assumption.
    return dict(**finding(all(r['status']=='PASS' for r in checks.values()),
                          'Direct gravity-only workpiece/tooling rest on the measured benchmark bench'),
                method='independent_direct_bench_rest',bodies=checks,form_closure=full,
                scope='Stationary gravity only; intermediate stacks, moving grasps and operation loads remain separate obligations')
