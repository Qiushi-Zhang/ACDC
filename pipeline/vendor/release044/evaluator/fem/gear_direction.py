"""Recover a missing nominal pitch-load angle from selected planar CAD flanks.

This uses the existing nearest compressive pitch-band selector. It never fills
in a conventional default angle. Nonplanar or locally ambiguous candidates stay gaps.
The counterpart must still pass the same compressive finite-flank selection.
Each finite contact and torque sign has its own direction. Separate measured
patches need not share one angle; no common nominal angle is inferred from them.
"""
import math
import numpy as np


def angle_from_normals(normals,er,et,sign,radial_sign):
    n=np.asarray(normals,float);er=np.asarray(er,float);et=np.asarray(et,float)
    if (er.shape!=(3,) or et.shape!=(3,) or not np.isfinite([er,et]).all()
        or abs(np.linalg.norm(er)-1)>1e-7 or abs(np.linalg.norm(et)-1)>1e-7
        or abs(er@et)>1e-7 or max(abs(er[2]),abs(et[2]))>1e-7
        or sign not in (-1,1) or radial_sign not in (-1,1)):
        raise ValueError('Measured transverse orthonormal pitch frame and signed load required')
    if n.ndim!=2 or n.shape[1]!=3 or not len(n) or not np.isfinite(n).all():
        raise ValueError('Finite measured flank normals required')
    if np.max(np.abs(np.linalg.norm(n,axis=1)-1))>1e-7 or np.max(np.abs(n[:,2]))>1e-7:
        raise ValueError('Only unit planar transverse flank normals supported')
    if any(float(v@n[0])<1-1e-7 for v in n):
        raise ValueError('Selected flank does not have one measured normal')
    radial=float(n[0]@er)*radial_sign;tangent=float(n[0]@et)*sign
    if min(radial,tangent)<=1e-8:raise ValueError('Measured flank does not establish compressive pitch direction')
    return math.atan2(radial,tangent)


def measure(shape,band,point,er,et,sign,radial_sign):
    from tooth_faces import choose
    selected=choose(shape,dict(radial_band=band,moment_center_mm=list(point),force_N=(-sign*np.asarray(et)).tolist()))
    normals=[]
    for number in selected:
        f=shape.Faces[number-1]
        if type(f.Surface).__name__!='Plane':raise ValueError('Missing angle requires planar measured flanks')
        normals.append(list(f.normalAt(*f.Surface.parameter(f.CenterOfMass))))
    try:
        alpha=angle_from_normals(normals,er,et,sign,radial_sign)
    except ValueError as exc:
        if str(exc)!='Selected flank does not have one measured normal':raise
        # A connected finite load patch may span several planar facets. Its
        # local direction is measured on the nearest actual facet, not averaged
        # across the patch. At a tied corner, all nearest normals must agree.
        import FreeCAD as A
        import Part
        target=Part.Vertex(A.Vector(*point))
        distances=[float(shape.Faces[n-1].distToShape(target)[0]) for n in selected]
        if not all(math.isfinite(d) and d>=0 for d in distances):
            raise ValueError('Invalid nearest-flank distance')
        nearest=min(distances);indices=[i for i,d in enumerate(distances) if d<=nearest+1e-7]
        local=[normals[i] for i in indices]
        alpha=angle_from_normals(local,er,et,sign,radial_sign)
        return alpha,dict(method='nearest-unique-local-planar-flank-normal',
            faces=[selected[i] for i in indices],normals=local,pressure_angle_deg=math.degrees(alpha),
            connected_patch_faces=selected,connected_patch_normals=normals,
            patch_distances_mm=distances,nearest_distance_mm=nearest,distance_tie_tolerance_mm=1e-7,
            scope='Local nominal direction only; connected finite load patch is selected separately')
    return alpha,dict(method='nearest-compressive-planar-flank-normal',faces=selected,normals=normals,pressure_angle_deg=math.degrees(alpha))


def contact_direction(shape,band,point,er,et,sign,radial_sign):
    """Return this contact's certified direction, with no cross-contact state.

    The existing finite-patch selector, local coplanarity, transverse frame and
    compressive quadrant checks still apply. This is a local nominal load
    direction, not a claim of a shared involute pressure angle or conjugacy.
    """
    alpha,proof=measure(shape,band,point,er,et,sign,radial_sign)
    normal=sign*np.asarray(et)*math.cos(alpha)+radial_sign*np.asarray(er)*math.sin(alpha)
    if any(float(normal@np.asarray(n))<1-1e-7 for n in proof['normals']):
        raise ValueError('Contact direction differs from its measured local flank')
    proof=dict(proof,direction_scope='individual finite pitch-band contact and torque sign',
               direction=normal.tolist(),common_stage_pressure_angle_inferred=False)
    return normal,proof
