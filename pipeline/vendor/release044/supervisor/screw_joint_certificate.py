"""Continuous ideal-joint closure bounds for constant spatial screw paths.

Two sufficient reference families are covered: common rigid motion, and
coaxial spin/slide about the measured joint axis. Original approximate twists
are not snapped. Bounds account for their coefficient defects over the whole
parameter interval. This certifies ideal pose equations within a stated
numerical tolerance, never CAD engagement or equilibrium/contact forces.
"""
import numpy as np
from .finite_joint import ROWS,rotation_matrix


def closure_bound(kind,frame,point,twist_a,twist_b,parameter_limit,*,gap_tolerance_mm=1e-9):
    if kind not in ROWS:raise ValueError('No ideal joint proof for this kind')
    F=rotation_matrix(frame);p=np.asarray(point,float);a=np.asarray(twist_a,float);b=np.asarray(twist_b,float);T=float(parameter_limit)
    if p.shape!=(3,) or a.shape!=(6,) or b.shape!=(6,) or not np.isfinite(np.r_[p,a,b,T,gap_tolerance_mm]).all() or T<=0 or gap_tolerance_mm<=0:
        raise ValueError('Finite spatial twists, measured point and bounded interval required')
    # Twists are [spatial translation V, angular velocity w]. The relative
    # principal log stays in a ball of radius<2rad; there its differential
    # operator norm is <2. No crossing of the pi branch is admitted.
    if T*(np.linalg.norm(a[3:])+np.linalg.norm(b[3:]))>=2:
        raise ValueError('Relative principal-log proof interval is too wide')
    axis=F[:,2];rows=ROWS[kind];candidates=[]
    common=(a+b)/2
    references=[('common-rigid-motion',common,common,0.,0.)]
    alpha=float(a[3:]@axis);beta=float(b[3:]@axis)
    va=float(axis@(a[:3]+np.cross(a[3:],p)));vb=float(axis@(b[:3]+np.cross(b[3:],p)))
    aa=np.r_[va*axis-np.cross(alpha*axis,p),alpha*axis]
    bb=np.r_[vb*axis-np.cross(beta*axis,p),beta*axis]
    references.append(('coaxial-spin-slide',aa,bb,va-vb,alpha-beta))
    for name,ra,rb,dv,dw in references:
        defects=[z-ref for z,ref in ((a,ra),(b,rb))]
        # Difference of two rigid point ODEs: propagator is orthogonal, so
        # ||delta p|| <= T (||delta w|| max||p_reference|| + ||delta V||).
        point_errors=[]
        for ref,delta in zip((ra,rb),defects):
            point_bound=np.linalg.norm(p)+T*np.linalg.norm(ref[:3])
            point_errors.append(T*(np.linalg.norm(delta[3:])*point_bound+np.linalg.norm(delta[:3])))
        rotation_error=2*T*sum(np.linalg.norm(z[3:]) for z in defects)
        translation_error=sum(point_errors)+T*np.linalg.norm(defects[0][3:])*abs(dv)*T
        full=np.zeros(6)
        full[:3]=translation_error;full[3:]=10*rotation_error
        full[2]+=abs(dv)*T;full[5]+=10*abs(dw)*T
        selected=full[list(rows)];bound=float(max(selected,default=0))
        candidates.append(dict(reference_family=name,max_selected_gap_bound_mm=bound,
            per_selected_row_bounds_mm=selected.tolist(),twist_defects=[z.tolist() for z in defects]))
    best=min(candidates,key=lambda z:z['max_selected_gap_bound_mm'])
    return dict(**best,interval=[-T,T],numerical_gap_tolerance_mm=gap_tolerance_mm,
        ideal_closure_within_tolerance=best['max_selected_gap_bound_mm']<=gap_tolerance_mm,
        original_twists_unchanged=True,CAD_engagement_certified=False,loaded_equilibrium=False,
        all_candidates=candidates)
