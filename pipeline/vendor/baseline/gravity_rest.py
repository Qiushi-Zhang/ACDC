"""Sufficient gravity-only rest certificate on measured horizontal contact patches.

Applies to one uniform-material rigid workpiece and independently grounded support
geometry. In-plane translation/yaw need not be locked when no horizontal force or
operation torque is applied. This is not a machining/fastening holding certificate.
"""
import numpy as np
from scipy.spatial import ConvexHull, QhullError
from common import finding


def support_polygon(points,center,gravity):
    points=np.asarray(points,float);center=np.asarray(center,float);g=np.asarray(gravity,float)
    if center.shape!=(3,) or g.shape!=(3,) or not np.isfinite(center).all() or not np.isfinite(g).all() or np.linalg.norm(g)<1e-12:
        return finding(False,'Measured center and nonzero gravity direction must be finite')
    if points.ndim!=2 or points.shape[1]!=3 or len(points)<3 or not np.isfinite(points).all():
        return finding(False,'At least three noncollinear measured support points are required')
    g=g/np.linalg.norm(g);seed=np.eye(3)[np.argmin(abs(g))]
    u=np.cross(g,seed);u/=np.linalg.norm(u);v=np.cross(g,u)
    # Center at the mass centroid for translation invariance and conditioning.
    xy=np.column_stack(((points-center)@u,(points-center)@v))
    try:hull=ConvexHull(xy)
    except QhullError:return finding(False,'Measured support polygon is degenerate; tipping margin is not established')
    margin=float(min(-row[2]/np.linalg.norm(row[:2]) for row in hull.equations))
    return dict(**finding(margin>1e-6,
                          'Gravity projection is strictly inside the measured support polygon' if margin>1e-6 else 'Positive gravity tipping margin is not established by these measured supports'),
                tipping_margin_mm=margin,required_margin_mm=1e-6,support_polygon_mm=xy[hull.vertices].tolist(),
                scope='Nominal static gravity only; no horizontal force, working torque, handling acceleration or fixture strength certificate')


def audit(workpiece,supports,gravity=(0,0,-1)):
    from cad import volume_centroid
    if len(workpiece.Solids)!=1 or workpiece.Volume<=1e-9:
        return finding(False,'Gravity-rest adapter requires one verified uniform-material solid')
    return _measure(workpiece,supports,list(volume_centroid(workpiece)),gravity)


def audit_group(members,materials,supports,gravity=(0,0,-1)):
    """Caller must establish rigidity; mass properties are independently measured."""
    import Part
    from cad import volume_centroid
    from common import DENSITIES
    masses={};centers={}
    for identity,shape in members.items():
        if materials.get(identity) not in DENSITIES or len(shape.Solids)!=1 or shape.Volume<=1e-9:
            return finding(False,'Rigid-group gravity needs one measured solid and supported material per occurrence',instance_id=identity)
        masses[identity]=shape.Volume*DENSITIES[materials[identity]]
        centers[identity]=np.asarray(list(volume_centroid(shape)))
    if not masses:return finding(False,'Rigid-group gravity has no measured members')
    center=sum(masses[i]*centers[i] for i in masses)/sum(masses.values())
    result=_measure(Part.makeCompound(list(members.values())),supports,center.tolist(),gravity)
    result.update(member_masses_g=masses,group_mass_g=sum(masses.values()),
                  applicability='Current-state rigidity must be independently verified. Masses use actual per-occurrence volume and frozen material density; no submitted centroid is used.')
    return result


def _measure(workpiece,supports,center,gravity):
    import Part
    g=np.asarray(gravity,float)
    if g.shape!=(3,) or not np.isfinite(g).all() or np.linalg.norm(g)<1e-12:
        return finding(False,'Gravity direction is not a finite nonzero vector')
    g=g/np.linalg.norm(g);points=[];patches=[]
    for identity,support in supports.items():
        if workpiece.common(support).Volume>1e-6:
            return finding(False,'Overlapping interiors do not establish a gravity support',support=identity)
        for ai,af in enumerate(workpiece.Faces,1):
            if type(af.Surface).__name__!='Plane':continue
            an=af.normalAt(*af.Surface.parameter(af.CenterOfMass))
            if np.dot(list(an),g)<1-1e-7:continue
            for bi,bf in enumerate(support.Faces,1):
                if type(bf.Surface).__name__!='Plane':continue
                bn=bf.normalAt(*bf.Surface.parameter(bf.CenterOfMass))
                if an.dot(bn)>-1+1e-7:continue
                common=af.common(bf)
                if common.Area<=1e-6:continue
                candidates=[vertex.Point for vertex in common.Vertexes]
                # Verified points on curved patch boundaries form an inscribed
                # polygon, never an unsupported circumscribed approximation.
                for edge in common.Edges:candidates.extend(edge.discretize(Number=17))
                count=0
                for p in candidates:
                    if af.distToShape(Part.Vertex(p))[0]>1e-7 or bf.distToShape(Part.Vertex(p))[0]>1e-7:continue
                    points.append(list(p));count+=1
                patches.append(dict(support=identity,faces=[ai,bi],area_mm2=common.Area,verified_points=count))
    result=support_polygon(points,center,g)
    result.update(patches=patches,center_of_mass_mm=center,
                  applicability='Support bodies must be independently grounded; workpiece must have uniform density and no applied load except gravity. Those obligations are external to this adapter.')
    return result
