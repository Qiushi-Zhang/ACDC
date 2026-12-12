"""Measured aggregate contact certificate for interrupted zero-clearance seats.

Necessary nonpenetration rows at exact common-patch vertices prove the four
radial/tilt constraints. After those vanish, every cylindrical normal velocity
vanishes, so there is no untested contact inequality. Axial translation and spin
remain geometrically free. The caller separately applies the already published
nominal fitted-interface anti-creep rule; no friction capacity is inferred here.
"""
import numpy as np
import FreeCAD as A,Part
from bearing_nominal_cad import cylinder,interval
from bearing_nominal_network import DOFS,basis
from support_network import Network
EPS=1e-5
class SplitSeatGap(ValueError):
    def __init__(self, reason, evidence=None):
        super().__init__(reason)
        self.evidence = evidence or {}


def curved_rows(common, af, bf, net, names, divisions):
    """Necessary constraints from verified points, never an assumed full patch.

    Sparse constraints may certify absence of radial/tilt freedom. A feasible
    motion in this subset does NOT prove a physical escape and stays a gap.
    """
    rows=[]
    for face in common.Faces:
        if type(face.Surface).__name__ != 'Cylinder':
            raise SplitSeatGap('Aggregate common patch needs a cylindrical surface adapter')
        u0,u1,v0,v1=face.ParameterRange
        for i in range(divisions+1):
            for fraction in (0.25,0.75):
                p=face.valueAt(u0+(u1-u0)*i/divisions,v0+(v1-v0)*fraction)
                # UV rectangles may contain holes or trimmed-away regions.
                if Part.Vertex(p).distToShape(common)[0] > 1e-7:continue
                normal=af.normalAt(*af.Surface.parameter(p))
                other=bf.normalAt(*bf.Surface.parameter(p))
                if normal.dot(other)>-1+1e-7:
                    raise SplitSeatGap('Aggregate cylindrical contact normals are not opposed')
                net.ub.append(net.row(names[0],names[1],list(normal),list(p)))
                rows.append(dict(point_mm=list(p),normal=list(normal),verified_common_surface=True))
    return rows


def certificate(shapes,refs,measured):
    if abs(measured['diametral_clearance_mm'])>EPS:
        raise SplitSeatGap('Interrupted seat with nonzero radial interference/clearance needs a separate adapter')
    names=[r.rsplit(':Face',1)[0] for r in refs]
    selected=[shapes[n].Faces[int(r.rsplit(':Face',1)[1])-1] for n,r in zip(names,refs)]
    axis=A.Vector(*measured['axis']);origin=A.Vector(*measured['axis_point_mm'])
    intervals=[interval(f,list(axis)) for f in selected];lo=max(x[0] for x in intervals);hi=min(x[1] for x in intervals)
    candidates=[]
    for n,selected_face in zip(names,selected):
        r=selected_face.Surface.Radius;items=[]
        for i,f in enumerate(shapes[n].Faces,1):
            if type(f.Surface).__name__!='Cylinder' or f.Orientation!=selected_face.Orientation:continue
            c=cylinder(f)
            if abs(c['radius_mm']-r)>EPS or A.Vector(*c['axis']).cross(axis).Length>1e-7 or (A.Vector(*c['center_mm'])-origin).cross(axis).Length>EPS:continue
            items.append((n+':Face'+str(i),f))
        candidates.append(items)
    # Exact slab clipping limits aggregation to the declared axial engagement.
    slab=Part.makeCylinder(measured['shaft_diameter_mm']/2+1,hi-lo,origin+axis*(lo-origin.dot(axis)),axis)
    point=list(origin+axis*((lo+hi)/2-origin.dot(axis)))
    net=Network({names[0]:point,names[1]:point});net.joint(names[1],None,list(axis),point,DOFS,'reference')
    patches=[];samples=[];surfaces=[]
    for ar,af in candidates[0]:
        for br,bf in candidates[1]:
            common=af.common(bf).common(slab)
            if common.Area<=1e-6:continue
            rows=[]
            for v in common.Vertexes:
                p=v.Point;normal=af.normalAt(*af.Surface.parameter(p));other=bf.normalAt(*bf.Surface.parameter(p))
                if normal.dot(other)>-1+1e-7:raise SplitSeatGap('Aggregate cylindrical contact normals are not opposed')
                net.ub.append(net.row(names[0],names[1],list(normal),list(p)));rows.append(dict(point_mm=list(p),normal=list(normal)))
            patches.append(dict(faces=[ar,br],area_mm2=common.Area,samples=rows));samples.extend(rows)
            surfaces.append((common,af,bf,patches[-1]))
    if not samples:raise SplitSeatGap('No exact common patches for interrupted cylindrical seat')
    query=net.query('aggregate_radial_closure',names[0],names[1],list(axis),point,['tz','rz'],True)
    refinement=[]
    if query['verdict']!='YES':
        # Preserve the existing fast certificate; only enrich an inconclusive
        # vertex subset. Every new row is tied to the exact original common BRep.
        for divisions in (16,64,256):
            for common,af,bf,patch in surfaces:
                added=curved_rows(common,af,bf,net,names,divisions)
                patch['samples'].extend(added);samples.extend(added)
            query=net.query('aggregate_radial_closure',names[0],names[1],list(axis),point,['tz','rz'],True)
            refinement.append(dict(angular_divisions=divisions,necessary_sample_rows=len(samples),verdict=query['verdict']))
            if query['verdict']=='YES':break
    if query['verdict']!='YES':
        raise SplitSeatGap('Aggregate cylindrical patches do not prove bilateral radial and tilt closure',
            dict(faces=refs,patches=patches,query=query,refinement=refinement,
                 necessary_sample_rows=len(samples),
                 limitation='Subset motion is not a certified whole-surface physical escape'))
    directions=basis(list(axis));freedoms={}
    for dof,angular in [('tz',False),('rz',True)]:
        row=net.row(names[0],names[1],directions[2],point,angular)
        freedoms[dof]={str(sign):net.motion(row,sign) for sign in [-1,1]}
        if not all(x['available'] for x in freedoms[dof].values()):raise ArithmeticError('Aggregate seat unexpectedly removes an axial freedom')
    return dict(method='exact_aggregate_cylindrical_radial_closure',patches=patches,query=query,
                interval_mm=[lo,hi],axis=list(axis),point_mm=point,geometric_locks=['tx','ty','rx','ry'],
                preserved_freedoms=freedoms,nominal_anti_creep_rule='Existing fitted-interface rule applied separately',
                necessary_sample_rows=len(samples),**({'refinement':refinement} if refinement else {}))
