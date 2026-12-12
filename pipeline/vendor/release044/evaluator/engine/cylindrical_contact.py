"""Measured full circular contact, without fitted-seat or tightened-thread laws.

At each axial station, normal velocity has the form A*cos(theta)+B*sin(theta).
Nonpenetration for the entire circle requires A=B=0. Two distinct stations
therefore constrain the four transverse relative velocities. Axial translation
and spin remain free. No friction, axial retention or screw fastening is added.
"""
import math
import numpy as np
from bearing_nominal_cad import interval,patch_pair

class CylindricalGap(ValueError):pass

def measure(af,bf):
    if any(type(f.Surface).__name__!='Cylinder' for f in (af,bf)):
        raise CylindricalGap('Two cylindrical faces required')
    ax=np.array(list(af.Surface.Axis),float);ax/=np.linalg.norm(ax)
    origin=np.array(list(af.Surface.Center),float)
    other=np.array(list(bf.Surface.Axis),float)
    if (np.linalg.norm(np.cross(ax,other))>1e-7 or
        np.linalg.norm(np.cross(np.array(list(bf.Surface.Center))-origin,ax))>1e-7 or
        abs(af.Surface.Radius-bf.Surface.Radius)>1e-7):
        raise CylindricalGap('Cylinders do not share an axis and radius')
    try:patch=patch_pair(af,bf)
    except ValueError as exc:raise CylindricalGap(str(exc))
    common=af.common(bf)
    if len(common.Faces)!=1 or type(common.Faces[0].Surface).__name__!='Cylinder':
        raise CylindricalGap('Single full circular contact band required')
    f=common.Faces[0];lo,hi=interval(f,ax.tolist());radius=float(af.Surface.Radius)
    if radius<=1e-7 or hi-lo<=1e-7:raise CylindricalGap('Positive radius and axial extent required')
    if abs(abs(f.ParameterRange[1]-f.ParameterRange[0])-2*math.pi)>1e-7:
        raise CylindricalGap('Contact does not cover the full circle')
    area=2*math.pi*radius*(hi-lo)
    if abs(f.Area-area)>max(1e-6,area*1e-7):
        raise CylindricalGap('Contact has holes or incomplete axial coverage')
    # Check the two measured end circles, not just the aggregate area.
    levels=[]
    for edge in f.Edges:
        c=edge.Curve
        if type(c).__name__!='Circle':continue
        if (abs(float(c.Radius)-radius)>1e-7 or
            np.linalg.norm(np.cross(np.array(list(c.Axis)),ax))>1e-7 or
            np.linalg.norm(np.cross(np.array(list(c.Center))-origin,ax))>1e-7):
            raise CylindricalGap('Circular boundary does not match the contact axis')
        levels.append(float(np.array(list(c.Center))@ax))
    if any(not any(abs(z-e)<1e-7 for e in levels) for z in [lo,hi]):
        raise CylindricalGap('Full circular band endpoints unavailable')
    point=origin+ax*((lo+hi)/2-origin@ax)
    return dict(model='measured-full-cylindrical-contact-v1',axis=ax.tolist(),point_mm=point.tolist(),
        interval_mm=[lo,hi],radius_mm=radius,area_mm2=area,patch=patch,locks=['tx','ty','rx','ry'],
        preserved_freedom=['tz','rz'],tightened_screw=False,fitted_anti_creep=False,
        proof='Full-circle normal nonpenetration at two distinct axial stations; no axial or torsional constraint')
