"""Sufficient whole-body certificate for frictionless coaxial rim motion.

A conservatively containing body of revolution is invariant under EVERY spin,
not sampled angles. Continuous BRep sweeps of that envelope certify a two-sided
axial neighborhood. The independently measured bilateral space must be a
subset of coaxial translation/spin. This supplies no new restraint, no force
model, and no exemption from the separately evaluated rubbing rule.
"""
import math
import FreeCAD as A, Part
import numpy as np
from brep_bounds import bounds
from sweep import pair
from bearing_nominal_network import basis

EPS=1e-5
VOL=1e-7

def corners(shape):
    b=bounds(shape)
    return np.array([[x,y,z] for x in [b.XMin,b.XMax] for y in [b.YMin,b.YMax] for z in [b.ZMin,b.ZMax]])

def envelope(shape,origin,axis):
    """Outer radial bounds are conservative; inner bounds are exact CAD distance.
    Containment is additionally checked by Boolean difference. Extra volume
    only makes the certificate harder to obtain, never invents clearance.
    """
    xyz=corners(shape)-origin;zs=xyz@axis;lo,hi=float(min(zs)),float(max(zs))
    rmax=max(np.linalg.norm(x-axis*(x@axis)) for x in xyz)
    if hi-lo<=EPS or rmax<=EPS:return None
    levels=[lo,hi]
    for f in shape.Faces:
        if type(f.Surface).__name__=='Plane' and abs(abs(np.array(list(f.normalAt(0,0)))@axis)-1)<1e-7:
            levels.append(float((np.array(list(f.CenterOfMass))-origin)@axis))
    levels.sort();unique=[]
    for z in levels:
        if not unique or z-unique[-1]>1e-8:unique.append(z)
    pieces=[];records=[]
    for low,high in zip(unique,unique[1:]):
        if high-low<=1e-8:continue
        start=origin+axis*low
        slab=Part.makeCylinder(float(rmax),high-low,A.Vector(*start),A.Vector(*axis))
        portion=shape.common(slab)
        if portion.Volume<=VOL:continue
        line=Part.makeLine(A.Vector(*(origin+axis*(low-1))),A.Vector(*(origin+axis*(high+1))))
        inner=float(portion.distToShape(line)[0])
        bound=slab.cut(Part.makeCylinder(inner,high-low,A.Vector(*start),A.Vector(*axis))) if inner>EPS else slab
        missing=float(portion.cut(bound).Volume)
        if missing>VOL:return None
        pieces.append(bound);records.append(dict(interval_mm=[low,high],inner_radius_mm=inner,outer_radius_mm=float(rmax),missing_volume_mm3=missing))
    if not pieces:return None
    bound=Part.makeCompound(pieces)
    missing=float(shape.cut(bound).Volume)
    if missing>VOL:return None
    return bound,dict(slabs=records,whole_body_missing_volume_mm3=missing,method='CAD-containing annular slabs invariant under every angle about measured axis')

def certificate(net,null,a,b,shapes):
    sa,sb=shapes[a],shapes[b]
    if sa.distToShape(sb)[0]>EPS or sa.common(sb).Volume>VOL:return None
    section=sa.section(sb)
    if not section.Edges:return None
    candidates=[]
    for edge in section.Edges:
        c=edge.Curve
        if type(c).__name__!='Circle':return None
        origin=np.array(list(c.Center),float);axis=np.array(list(c.Axis),float);axis/=np.linalg.norm(axis);r=float(c.Radius)
        if r<=EPS:return None
        # Deduplicate split CAD edges by their physical complete circular locus.
        if not any(np.linalg.norm(origin-x[0])<=EPS and abs(r-x[2])<=EPS and np.linalg.norm(np.cross(axis,x[1]))<1e-7 for x in candidates):candidates.append((origin,axis,r))
    origin,axis,_=candidates[0]
    if any(np.linalg.norm(np.cross(o-origin,axis))>EPS or np.linalg.norm(np.cross(ax,axis))>1e-7 for o,ax,r in candidates):return None
    circles=[]
    for o,ax,r in candidates:
        analytic=Part.Wire([Part.makeCircle(r,A.Vector(*o),A.Vector(*ax))])
        missing=float(analytic.cut(section).Length)
        if missing>max(EPS,2*math.pi*r*1e-7):return None
        circles.append(dict(center_mm=o.tolist(),axis=ax.tolist(),radius_mm=r,length_mm=2*math.pi*r,missing_length_mm=missing))
    dirs=basis(axis)
    prohibited=np.array([net.row(a,b,d,origin,angular) for angular in [False,True] for d in dirs[:2]])
    residual=float(np.max(np.abs(prohibited@null),initial=0))
    if residual>1e-9:return None
    # Do not use this contact in its own proof. All rows precede contact scan.
    travel=.01
    for mover,obstacle in sorted([(a,b),(b,a)],key=lambda p:len(shapes[p[0]].Faces)):
        result=envelope(shapes[mover],origin,axis)
        if result is None:continue
        bound,proof=result
        overlap=float(bound.common(shapes[obstacle]).Volume)
        if overlap>VOL:continue
        checks=[]
        for sign in [-1,1]:
            check=pair(bound,shapes[obstacle],[[0,0,0],(sign*travel*axis).tolist()])
            if check.get('category')!='ENGINEERING' or check.get('verdict')!='YES':break
            checks.append(dict(sign=sign,result=check))
        if len(checks)!=2:continue
        return dict(model='whole-body-coaxial-envelope-v1',instances=[a,b],axis=axis.tolist(),point_mm=origin.tolist(),
          circles=circles,independent_transverse_residual=residual,moving_envelope_body=mover,obstacle=obstacle,
          envelope=proof,envelope_overlap_mm3=overlap,axial_neighborhood_each_sign_mm=travel,continuous_sweeps=checks,
          rule='All allowed relative twists are coaxial translation/spin; containing axisymmetric envelope has a continuously clear two-sided axial neighborhood. No added motion row.',
          motion_scope='Infinitesimal nominal rigid-body motion; full-angle containing-envelope proof. Not an assembly path or loaded deformation solution.',
          force_coverage='NOT_PROVIDED: kinematic redundancy is not zero reaction force; FEM must retain an independent prerequisite zero or report a contact-force capability gap.')
    return None
