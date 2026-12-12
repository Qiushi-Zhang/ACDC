"""Coordinate-invariant analytic cylinder metadata; no declaration-based geometry."""
import math
import numpy as np


def bounds(face,axis):
    own=np.asarray(face['Axis'],float)
    if abs(np.linalg.norm(own)-1)>1e-7:return None
    alignment=float(np.dot(own,axis))
    if abs(abs(alignment)-1)>1e-7:return None
    span=face.get('axial_interval_mm')
    if span is None:
        # Legacy measured records only support world-Z bounds. Never interpret
        # an oblique world bounding box as axial extent.
        if np.linalg.norm(own[:2])>1e-7:return None
        lo,hi=face['bbox_mm'][0][2],face['bbox_mm'][1][2]
        span=[lo,hi] if own[2]>0 else [-hi,-lo]
    if len(span)!=2 or not np.isfinite(span).all() or span[1]<=span[0]:return None
    return list(span) if alignment>0 else [-span[1],-span[0]]


def full_cylinder(face):
    try:
        axis=np.asarray(face['Axis'],float);radius=float(face['Radius']);area=float(face['area_mm2'])
        if axis.shape!=(3,) or not np.isfinite([*axis,radius,area]).all() or radius<=0:return False
        span=bounds(face,axis)
        if span is None:return False
        expected=2*math.pi*radius*(span[1]-span[0])
        return expected>1e-6 and abs(area-expected)<=max(1e-6,expected*1e-7)
    except (KeyError,TypeError,ValueError,IndexError):return False


def pair_frame(hole,shaft,tolerance=1e-5):
    try:
        if not full_cylinder(hole) or not full_cylinder(shaft):return None
        axis=np.asarray(hole['Axis'],float);a=np.asarray(hole['Center'],float);b=np.asarray(shaft['Center'],float)
        if a.shape!=(3,) or b.shape!=(3,) or not np.isfinite([*a,*b]).all():return None
        if np.linalg.norm(np.cross(a-b,axis))>tolerance:return None
        ha=bounds(hole,axis);sa=bounds(shaft,axis)
        if ha is None or sa is None:return None
        low=max(ha[0],sa[0]);high=min(ha[1],sa[1])
        if high-low<=1e-5:return None
        origin=a+axis*(low-np.dot(a,axis))
        return dict(axis=axis.tolist(),origin_mm=origin.tolist(),axial_interval_mm=[low,high],length_mm=high-low)
    except (KeyError,TypeError,ValueError,IndexError):return None
