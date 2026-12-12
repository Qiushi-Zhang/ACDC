"""Independent protected-region measurements for nominal annular bearing rings.

The protected annulus is reconstructed from actual full-width ring surfaces,
not trusted from a submitted core solid. Noncanonical rings are unsupported;
this adapter never interprets that as a physical failure. Bearing type, ring
attachment, support rank, axial retention and source identity remain separate.
"""
import math
import FreeCAD as A
import Part
from translation_contacts import interval


def surface_candidates(shape, orientation):
    result=[]
    for index,face in enumerate(shape.Faces,1):
        if type(face.Surface).__name__!='Cylinder' or face.Orientation!=orientation:continue
        surface=face.Surface;axis=surface.Axis;axis.normalize()
        lo,hi=interval(shape,axis);fl,fh=interval(face,axis)
        full=2*math.pi*surface.Radius*(fh-fl)
        if (hi-lo>1e-5 and fl<=lo+1e-7 and fh>=hi-1e-7
            and abs(face.Area-full)<=max(1e-6,full*1e-7)):
            result.append({'face':index,'radius':surface.Radius,'axis':axis,
                           'center':surface.Center,'bounds':(lo,hi)})
    return result


def audit(bearing, shapes):
    result={'bearing_id':bearing.get('bearing_id'),'status':'NOT_ESTABLISHED',
            'scope':'Protected annular internal region only; not a complete bearing certificate'}
    try:
        inner_id=bearing['inner_ring']['instance'];outer_id=bearing['outer_ring']['instance']
        own=set(bearing['solids'])
        if inner_id==outer_id or not {inner_id,outer_id}<=own or not own<=set(shapes):
            raise ValueError('Distinct ring and bearing occurrence inventory required')
        inner,outer=shapes[inner_id],shapes[outer_id]
        inn=surface_candidates(inner,'Forward');out=surface_candidates(outer,'Reversed')
        if not inn or not out:raise ValueError('Full-width cylindrical ring boundaries unavailable')
        a=max(inn,key=lambda c:c['radius']);b=min(out,key=lambda c:c['radius'])
        axis=a['axis'];delta=b['center']-a['center']
        if axis.cross(b['axis']).Length>1e-7 or delta.cross(axis).Length>1e-5:
            raise ValueError('Ring axes do not meet nominal coaxial tolerances')
        il,ih=interval(inner,axis);ol,oh=interval(outer,axis);lo=max(il,ol);hi=min(ih,oh)
        if hi-lo<=1e-5 or b['radius']-a['radius']<=1e-5:
            raise ValueError('Positive protected annulus between ring boundaries unavailable')
        base=a['center']+axis*(lo-a['center'].dot(axis))
        envelope=Part.makeCylinder(b['radius'],hi-lo,base,axis).cut(
            Part.makeCylinder(a['radius'],hi-lo,base,axis))
        # A flange/shoulder inside the reconstructed region invalidates this
        # simple adapter. Do not silently shrink the region around that feature.
        if any(envelope.common(s).Volume>1e-6 for s in (inner,outer)):
            raise ValueError('Ring geometry requires a nonuniform protected-envelope adapter')
        proxies=sorted(own-{inner_id,outer_id})
        if not proxies or any(shapes[i].Volume<=1e-6 or shapes[i].cut(envelope).Volume>1e-6 for i in proxies):
            raise ValueError('Protected-envelope proxy geometry is not contained in the independently measured bearing interior')
        collisions=[];checked=[];eb=envelope.BoundBox
        for identity,shape in shapes.items():
            if identity in own:continue
            checked.append(identity);sb=shape.BoundBox
            if any(getattr(sb,k+'Max')<getattr(eb,k+'Min') or getattr(sb,k+'Min')>getattr(eb,k+'Max') for k in 'XYZ'):continue
            volume=envelope.common(shape).Volume
            if volume>1e-6:collisions.append({'instance_id':identity,'overlap_mm3':volume})
        result.update(status='FAIL' if collisions else 'PASS',
                      finding_code='demonstrated_failure' if collisions else 'verified_pass',
                      kinematic_proxy_occurrences=proxies,core_proxy_containment_verified=True,
                      inner_boundary_face=f'{inner_id}:Face{a["face"]}',
                      outer_boundary_face=f'{outer_id}:Face{b["face"]}',
                      axis=list(axis),origin_mm=list(base),length_mm=hi-lo,
                      radial_interval_mm=[a['radius'],b['radius']],volume_mm3=envelope.Volume,
                      checked_occurrences=sorted(checked),excluded_own_bearing_occurrences=sorted(own),
                      collisions=collisions,reason='Foreign geometry intersects protected bearing region' if collisions else 'No foreign geometry occupies independently reconstructed protected bearing region')
    except (ValueError,KeyError,TypeError) as error:
        result.update(reason=str(error),finding_code='missing_evidence')
    return result
