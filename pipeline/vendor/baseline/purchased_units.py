"""Source-backed supplied bearing units for assembly provenance and handling only.

This does not make the inner and outer rings rigidly coupled in operation. The
bounded handling adapter covers canonical annular, non-separable deep-groove units
with a complete interior occupancy proxy. Other shapes/types remain unsupported.
"""
from collections import Counter
from common import finding

REFERENCE='https://www.jtekt.co.jp/products/bearing/en/support/bearing-knowledge/4-0000.html'


def candidates(rotation,procurement,known):
    result=[];bearings=rotation.get('bearings',[])
    counts=Counter(i for b in bearings for i in b.get('solids',[]))
    for b in bearings:
        ids=b.get('solids',[]);members=set(ids);reasons=[]
        if len(members)!=len(ids) or len(members)<3 or not members<=set(known) or any(counts[i]!=1 for i in members):
            reasons.append('Bearing occurrence inventory is absent, duplicated or shared between purchased units')
        rings=[b.get(k,{}).get('instance') for k in ['inner_ring','outer_ring']]
        if len(set(rings))!=2 or not set(rings)<=members:reasons.append('Distinct inner/outer rings must belong to the purchased unit')
        matches=[]
        for item in procurement.get('items',[]):
            for unit in item.get('unit_groups',[]):
                if set(unit)==members and len(unit)==len(members):matches.append(item)
        if len(matches)!=1:reasons.append('Exactly one evaluated purchase-unit mapping is required')
        item=matches[0] if len(matches)==1 else {}
        if item.get('status')!='PASS':reasons.append('Exact product identity, dimensions and quantity have not passed independent procurement checks')
        interpreted=item.get('interpretation') or {}
        if (b.get('type')!='single_row_deep_groove' or interpreted.get('bearing_type')!='single_row_deep_groove'
            or not any(e.get('dimension')=='bearing_type' for e in item.get('retrieved_evidence',[]))):
            reasons.append('Source-backed single-row deep-groove bearing type is required for this non-separable handling adapter')
        result.append(dict(bearing_id=b.get('bearing_id'),members=sorted(members),grasp_candidates=rings,
                           purchase_item_id=item.get('item_id'),source_url=item.get('source_url'),
                           **finding(not reasons,'Verified purchased-unit identity and supported non-separable type' if not reasons else '; '.join(reasons))))
    return result


def audit(rotation,procurement,shapes):
    import FreeCAD as A
    import Part
    from bearing_envelopes import audit as envelope,surface_candidates
    from translation_contacts import interval
    rows=candidates(rotation,procurement,shapes)
    for b,row in zip(rotation.get('bearings',[]),rows):
        if row['status']!='PASS':continue
        try:
            own={i:shapes[i] for i in row['members']};env=envelope(b,own)
            if env['status']!='PASS':raise ValueError('Independent bearing interior geometry is not established: '+env['reason'])
            axis=A.Vector(*env['axis']);origin=A.Vector(*env['origin_mm']);height=env['length_mm']
            rings={}
            for side in ['inner_ring','outer_ring']:
                identity=b[side]['instance'];shape=own[identity]
                inside=surface_candidates(shape,'Reversed');outside=surface_candidates(shape,'Forward')
                if len(inside)!=1 or len(outside)!=1:raise ValueError('Handling shape needs a separate validated noncanonical ring adapter')
                lo,hi=interval(shape,axis)
                if abs(lo-origin.dot(axis))>1e-7 or abs(hi-lo-height)>1e-7:raise ValueError('Ring axial spans do not match the verified unit envelope')
                ri,ro=inside[0]['radius'],outside[0]['radius']
                if ri<=0 or ro<=ri:raise ValueError('Positive annular ring dimensions required')
                expected=Part.makeCylinder(ro,height,origin,axis).cut(Part.makeCylinder(ri,height,origin,axis))
                if shape.cut(expected).Volume>1e-6 or expected.cut(shape).Volume>1e-6:raise ValueError('Ring geometry is not the independently reconstructed complete annulus')
                rings[side]=dict(inner_radius_mm=ri,outer_radius_mm=ro)
            ri,ro=env['radial_interval_mm']
            expected=Part.makeCylinder(ro,height,origin,axis).cut(Part.makeCylinder(ri,height,origin,axis))
            proxies=[own[i] for i in env['kinematic_proxy_occurrences']]
            proxy=proxies[0]
            for shape in proxies[1:]:proxy=proxy.fuse(shape)
            if sum(s.Volume for s in proxies)-proxy.Volume>1e-6:raise ValueError('Interior proxy occurrences overlap and duplicate physical occupancy')
            if expected.cut(proxy).Volume>1e-6:raise ValueError('Complete interior occupancy proxy required for spin-invariant handling clearance')
            row.update(geometry=env,ring_dimensions=rings,handling_model='nominal_nonseparable_axisymmetric_unit',
                       complete_occupancy_verified=True,
                       preserved_internal_dof='Relative ring rotation about measured axis; NOT a rigid operating connection',
                       scope='Purchased-unit provenance and nominal handling retention only. External grasp, press-force application, finite capacity, ring seating and operational support are separate.')
        except (ValueError,KeyError,IndexError) as error:row.update(finding(False,str(error)))
    return dict(units=rows,reference=REFERENCE,
                scope='JTEKT Table 4-1 classifies deep-groove ball bearings as non-separable. Exact submitted product type must be independently retrieved. Canonical geometry and complete proxy occupancy are additional evaluator applicability checks, not supplier claims.')


def matching_operation(operation,step,verified):
    ids=operation.get('instances',[]);members=set(ids)
    matches=[u for u in (verified or {}).get('units',[]) if u.get('status')=='PASS'
             and u.get('handling_model')=='nominal_nonseparable_axisymmetric_unit'
             and u.get('complete_occupancy_verified') is True and u.get('geometry',{}).get('status')=='PASS'
             and set(u['members'])==members and len(ids)==len(members)]
    if len(matches)!=1:return None
    unit=matches[0];held=operation.get('grasped_instance')
    if held not in unit.get('grasp_candidates',[]):return None
    present=set(step.get('before',{}))&members
    if present and present!=members:return None
    return unit
