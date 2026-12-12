"""Measured straight hex-driver engagement; foreign-body travel is separate.

Only a source-backed actual prismatic hex recess is supported. Cylindrical tool
rotation envelopes are used around foreign bodies; the driven socket instead
receives the actual matching hex section, which rotates with the screw.
"""
import math
from common import finding
from tool_access import validate_paths,validate_spec


def working_path(entry,body_path):
    from tool_access import vector
    if not entry or not isinstance(body_path,list) or len(body_path)<2 or not all(vector(p) for p in [entry[-1],*body_path]):return None
    return [[entry[-1][k]+p[k]-body_path[0][k] for k in range(3)] for p in body_path]


def operation(final_shape,identity,entry,withdrawal,axis,spec,procurement,body_path):
    """Driver is engaged before translating with the screw through its stroke."""
    import FreeCAD as A
    working=working_path(entry,body_path)
    if working is None:return finding(False,'Continuous screw motion is required to reconstruct driver working travel')
    valid=validate_paths(entry,withdrawal,axis,working)
    if valid['status']!='PASS':return valid
    start=final_shape.copy();start.translate(A.Vector(*[body_path[0][k]-body_path[-1][k] for k in range(3)]))
    initial=audit(start,identity,entry,list(reversed(entry)),axis,spec,procurement)
    final=audit(final_shape,identity,list(reversed(withdrawal)),withdrawal,axis,spec,procurement)
    return dict(**finding(initial['status']=='PASS' and final['status']=='PASS',
                         'Measured engagement remains invariant while the driver follows the screw',
                         any(r['finding_code']=='demonstrated_failure' for r in [initial,final])),
                initial_engagement=initial,final_engagement=final,working_tip_path=working,
                scope='Common-translation driver/screw stroke; foreign-body swept rotation envelope, nominal thread insertion, holding and seating are independent obligations')


def source_dimensions(procurement,identity):
    matches=[item for item in procurement.get('items',[]) if item.get('status')=='PASS'
             and any(unit==[identity] for unit in item.get('unit_groups',[]))]
    if len(matches)!=1:return None
    item=matches[0];evidence={e.get('dimension') for e in item.get('retrieved_evidence',[])}
    values=(item.get('interpretation') or {}).get('dimensions_mm',{})
    keys=['socket_af','socket_depth']
    if not all(k in evidence and isinstance(values.get(k),(float,int)) and not isinstance(values[k],bool)
               and math.isfinite(values[k]) and values[k]>0 for k in keys):return None
    return {k:values[k] for k in keys}


def audit(shape,identity,entry,withdrawal,axis,spec,procurement):
    import FreeCAD as A
    import Part
    from translation_contacts import interval
    valid=validate_paths(entry,withdrawal,axis)
    if valid['status']!='PASS':return valid
    valid_spec=validate_spec(spec)
    if valid_spec['status']!='PASS':return valid_spec
    dimensions=source_dimensions(procurement,identity)
    if dimensions is None:return finding(False,'Exact purchased screw needs retrieved socket_af and socket_depth evidence',body=identity)
    af=spec.get('drive_hex_af_mm')
    if not isinstance(af,(int,float)) or isinstance(af,bool) or not math.isfinite(af) or af<=0:
        return finding(False,'Selected tool has no frozen positive hex-drive size',body=identity)
    if abs(af-dimensions['socket_af'])>1e-5:
        return finding(False,'Selected driver hex size differs from retrieved screw socket',True,body=identity,
                       driver_af_mm=af,socket_af_mm=dimensions['socket_af'])
    axis=A.Vector(*axis);axis.normalize();tip=A.Vector(*entry[-1]);top=interval(shape,axis)[1]
    depth=top-tip.dot(axis)
    if depth<=1e-7 or depth>spec['tip_length_mm']+1e-7:
        return finding(False,'Operating tip does not establish positive reachable socket engagement',body=identity,engagement_depth_mm=depth)
    walls=[]
    for index,face in enumerate(shape.Faces,1):
        if type(face.Surface).__name__!='Plane':continue
        normal=face.normalAt(*face.Surface.parameter(face.CenterOfMass))
        if abs(normal.dot(axis))>1e-7:continue
        signed=normal.dot(face.CenterOfMass-tip)
        if abs(signed+af/2)>1e-7:continue
        lo,hi=interval(face,axis);height=hi-lo
        if abs(hi-top)>1e-7 or height<=1e-7:continue
        if abs(face.Area-height*af/math.sqrt(3))>1e-6:continue
        walls.append(dict(index=index,normal=normal,lo=lo,hi=hi))
    if len(walls)!=6:return finding(False,'Six complete measured hex-recess walls aligned with the driver axis are required',body=identity,measured_wall_count=len(walls))
    normals=[w['normal'] for w in walls]
    expected=[-1.,-.5,-.5,.5,.5,1.]
    if any(any(abs(x-y)>1e-7 for x,y in zip(sorted(n.dot(m) for m in normals),expected)) for n in normals):
        return finding(False,'Measured socket walls do not form a regular hexagon',body=identity)
    bottom=min(w['lo'] for w in walls)
    if any(abs(w['lo']-bottom)>1e-7 for w in walls):return finding(False,'Socket wall depths are inconsistent',body=identity)
    socket_depth=top-bottom
    if abs(socket_depth-dimensions['socket_depth'])>.05:
        return finding(False,'Measured socket depth differs from exact purchased component evidence',True,body=identity,cad_depth_mm=socket_depth,catalog_depth_mm=dimensions['socket_depth'])
    if tip.dot(axis)<bottom-1e-7:return finding(False,'Driver tip extends below the measured socket',True,body=identity)
    # All target-relative path points remain on this same open socket axis and
    # never go deeper than the certified operating pose. This is a continuous
    # extrusion certificate, not sparse collision sampling.
    for phase,path in [('entry',entry),('withdrawal',withdrawal)]:
        if any((A.Vector(*p)-tip).cross(axis).Length>1e-7 or (A.Vector(*p)-tip).dot(axis)<-1e-7 for p in path):
            return finding(False,'Driven-body clearance requires a straight coaxial path no deeper than the operating tip',body=identity,phase=phase)
    if A.Vector(*entry[0]).dot(axis)<top or A.Vector(*withdrawal[-1]).dot(axis)<top:
        return finding(False,'Driver paths must enter from and return beyond the socket opening',body=identity)
    # An outward radial socket wall normal sets the bit phase; no submitted
    # roll angle can bypass actual hex contact geometry.
    u=-normals[0];v=axis.cross(u);radius=af/math.sqrt(3)
    points=[tip+(u*math.cos(math.pi/6+k*math.pi/3)+v*math.sin(math.pi/6+k*math.pi/3))*radius for k in range(6)]
    wire=Part.makePolygon(points+[points[0]])
    bit=Part.Face(wire).extrude(axis*spec['tip_length_mm'])
    offset=spec['tip_length_mm'];pieces=[bit]
    for piece in ['shaft','handle']:
        pieces.append(Part.makeCylinder(spec[piece+'_radius_mm'],spec[piece+'_length_mm'],tip+axis*offset,axis))
        offset+=spec[piece+'_length_mm']
    volume=Part.makeCompound(pieces).common(shape).Volume
    if volume>1e-6:return finding(False,'Actual hex bit or tool body intersects the driven screw at engagement',True,body=identity,overlap_mm3=volume)
    return dict(**finding(True,'Source-compatible measured hex engagement and continuous coaxial target clearance'),
                body=identity,driver_af_mm=af,socket_depth_mm=socket_depth,engagement_depth_mm=depth,
                socket_faces=[w['index'] for w in walls],target_overlap_mm3=volume,
                scope='Nominal driver fit and axial access only; foreign-body clearance, tightening reaction/retention, screw seating and thread engagement remain separate.')
