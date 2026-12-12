"""Sufficient exact-point closure for interrupted coaxial conical contacts.

Independent axial restraint leaves four transverse relative coordinates and
axial spin. For each coordinate, nonnegative combinations of measured contact
normal rows must reproduce BOTH signed coordinate vectors. Then unilateral
nonpenetration implies that coordinate is zero. Missing portions of the patch
are never filled. Failure of this sufficient test remains an evaluator gap.
"""
from brep_bounds import bounds as brep_bounds
import math
import numpy as np
from scipy.optimize import linprog
import FreeCAD as A
import Part
from bearing_nominal_cad import patch_pair
from bearing_nominal_network import basis


def measure_subset(af,bf):
    if any(type(f.Surface).__name__!='Cone' for f in (af,bf)):
        raise ValueError('Two measured conical faces required')
    axis=np.asarray(list(af.Surface.Axis),float);axis/=np.linalg.norm(axis)
    origin=np.asarray(list(af.Surface.Center),float)
    if (np.linalg.norm(np.cross(axis,list(bf.Surface.Axis)))>1e-7 or
        np.linalg.norm(np.cross(np.asarray(list(bf.Surface.Center))-origin,axis))>1e-7):
        raise ValueError('Measured cone faces are not coaxial')
    patch=patch_pair(af,bf);common=af.common(bf)
    if not common.Faces or any(type(f.Surface).__name__!='Cone' for f in common.Faces):
        raise ValueError('Positive-area common conical patches required')
    point=np.asarray(list(common.CenterOfMass),float) if hasattr(common,'CenterOfMass') else np.mean([list(f.CenterOfMass) for f in common.Faces],axis=0)
    point=origin+axis*float((point-origin)@axis)
    dirs=basis(axis);u,v=np.asarray(dirs[0]),np.asarray(dirs[1])
    scale=max(1.,brep_bounds(common,include_shape_tolerance=False).DiagonalLength)
    rows=[];points=[];seen=set();max_distance=0.;max_spin=0.
    for f in common.Faces:
        u0,u1,v0,v1=f.ParameterRange
        for fu in np.linspace(u0,u1,17):
            for fv in np.linspace(v0,v1,5):
                p=f.valueAt(float(fu),float(fv));key=tuple(round(x,9) for x in p)
                if key in seen:continue
                distances=[s.distToShape(Part.Vertex(p))[0] for s in (f,af,bf)]
                if max(distances)>1e-7:continue
                ua,va=af.Surface.parameter(p);ub,vb=bf.Surface.parameter(p)
                normal=np.asarray(list(af.normalAt(ua,va)),float);normal/=np.linalg.norm(normal)
                other=np.asarray(list(bf.normalAt(ub,vb)),float);other/=np.linalg.norm(other)
                opposed=float(normal@other)
                if opposed>-1+1e-7:continue
                delta=np.asarray(list(p))-point;moment=np.cross(delta/scale,normal)
                spin=abs(float(moment@axis))
                if not math.isfinite(spin) or spin>1e-9:raise ValueError('Measured normal does not preserve axial spin')
                row=[float(normal@u),float(normal@v),float(moment@u),float(moment@v)]
                if not np.all(np.isfinite(row)):raise ValueError('Non-finite contact normal row')
                seen.add(key);rows.append(row);points.append(dict(point_mm=list(p),normal=normal.tolist(),opposed_normal_dot=opposed,distances_mm=distances,reduced_normal_row=row,axial_spin_coefficient=spin))
                max_distance=max(max_distance,*distances);max_spin=max(max_spin,spin)
    if len(rows)<5:raise ValueError('Insufficient exact contact points for closure')
    matrix=np.asarray(rows);multipliers=[];worst=0.
    for i in range(4):
        for sign in (-1,1):
            target=np.zeros(4);target[i]=sign
            result=linprog(np.ones(len(rows)),A_eq=matrix.T,b_eq=target,bounds=[(0,None)]*len(rows),method='highs',options={'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
            if result.status!=0 or result.x is None:raise ValueError('Measured contact subset does not certify transverse closure')
            lam=np.asarray(result.x);residual=float(np.max(np.abs(matrix.T@lam-target)))
            if not np.all(np.isfinite(lam)) or min(lam)<-1e-12 or residual>1e-9 or sum(lam)>1e6:
                raise ValueError('Closure multiplier certificate failed independent numerical bounds')
            worst=max(worst,residual);multipliers.append(dict(coordinate=('tx','ty','rx','ry')[i],sign=sign,target=target.tolist(),multipliers=lam.tolist(),residual=residual))
    return dict(axis=axis.tolist(),point_mm=point.tolist(),patch=patch,contact_subset=dict(method='exact_contact_normals_positive_span',source_patch_area_mm2=common.Area,length_scale_mm=scale,basis=[u.tolist(),v.tolist(),axis.tolist()],points=points,dual_certificates=multipliers,max_recomputed_residual=worst,max_contact_distance_mm=max_distance,max_axial_spin_coefficient=max_spin,missing_contact_added=False,physical_geometry_changed=False))
