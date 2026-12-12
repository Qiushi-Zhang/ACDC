"""First-order unilateral rigid-contact analysis for measured CAD witnesses.

Not a submission trust boundary: callers must measure witnesses from CAD, check
initial nonpenetration and verify any bilateral idealization independently.
This module never turns a declared joint type into a mechanical constraint.
"""
import numpy as np
from scipy.optimize import linprog

def contact_row(point,normal,origin,scale):
    point=np.asarray(point,float);normal=np.asarray(normal,float);origin=np.asarray(origin,float)
    if any(v.shape!=(3,)or not np.isfinite(v).all()for v in [point,normal,origin]):raise ValueError('Finite 3-vectors required')
    length=np.linalg.norm(normal)
    if length<1e-12 or not np.isfinite(scale)or scale<=0:raise ValueError('Nonzero normal and positive scale required')
    n=normal/length
    return np.r_[n,np.cross((point-origin)/scale,n)]

def analyze(witnesses,origin,scale=1.,bilateral_rows=()):
    """Cq<=0 permits separation; analyze the feasible infinitesimal twist cone.

    q is translation / dimensionless rotation about origin, with angular rows
    scaled by a common length. Bounding q to [-1,1] makes the homogeneous cone
    LP finite without removing any direction. Every coordinate is optimized in
    both signs; matrix rank alone cannot certify unilateral form closure.
    """
    if not witnesses and not len(bilateral_rows):return {'status':'NOT_ESTABLISHED','reason':'No measured constraints','locked_dofs':[]}
    rows=np.array([contact_row(w['point_mm'],w['normal'],origin,scale)for w in witnesses]).reshape((-1,6))
    eq=np.array(bilateral_rows,float).reshape((-1,6))
    if not np.isfinite(eq).all():raise ValueError('Nonfinite bilateral constraint')
    limits=[];modes=[]
    for k in range(6):
        extrema=[]
        for sign in [-1,1]:
            objective=np.zeros(6);objective[k]=-sign
            solution=linprog(objective,A_ub=rows if len(rows)else None,b_ub=np.zeros(len(rows))if len(rows)else None,
                A_eq=eq if len(eq)else None,b_eq=np.zeros(len(eq))if len(eq)else None,
                bounds=[(-1,1)]*6,method='highs')
            if not solution.success:raise ValueError('Constraint feasibility solver did not certify a result')
            extrema.append(float(sign*solution.x[k]))
            if extrema[-1]>1e-7:modes.append(solution.x.tolist())
        limits.append(max(extrema))
    names=['tx','ty','tz','rx','ry','rz'];locked=[name for name,v in zip(names,limits)if v<=1e-7]
    return {'status':'FORM_CLOSED'if len(locked)==6 else'NOT_FORM_CLOSED','locked_dofs':locked,
            'coordinate_motion_bounds':dict(zip(names,limits)),'free_motion_witnesses':modes,
            'unilateral_rows':rows.tolist(),'bilateral_rows':eq.tolist(),
            'scope':'Measured zero-gap first-order rigid contact only; not friction, finite-load capacity, nonlinear stability or assembly feasibility.'}
