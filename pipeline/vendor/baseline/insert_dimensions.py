"""Source-to-CAD dimensional comparison for an explicitly identified STI model.

This is a representation/correspondence check, not a formed-thread, preparation,
tool, retention or installation certificate. Source dimensions are supplied only
after the procurement stage has checked their exact-product quotes and hashes.
"""
import math
from common import finding

REPRESENTATIONS={'sti_major_diameter','sti_minor_diameter'}


def positive(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and value>0


def installed_length(part,diameter):
    """A full nominal bore measures installed extent independently of world axes.

    Split/noncanonical bores are not reconstructed from boxes or declarations.
    These fields come from the CAD inventory, not submission metadata.
    """
    candidates=[]
    for f in part.get('faces',[]):
        if f.get('type')!='Cylinder' or f.get('orientation')!='Reversed':continue
        if not positive(f.get('Radius')) or abs(2*f['Radius']-diameter)>1e-5:continue
        length=f.get('axial_length_mm');span=f.get('angular_span_rad');area=f.get('area_mm2')
        if not all(positive(x) for x in (length,span,area)):continue
        if abs(span-2*math.pi)>1e-7 or abs(area-2*math.pi*f['Radius']*length)>1e-6:continue
        candidates.append(length)
    return candidates[0] if len(candidates)==1 else None


def compare(occurrence, measured_fits, dimensions, actual_hole, measurement):
    context=dict(insert=occurrence,dimension='prepared_hole',cad_mm=actual_hole,
                 receiver_measurement=measurement)
    if actual_hole is None:
        return dict(**finding(False,'Unique measured receiving cylinder is missing'),**context)
    candidates=measurement.get('candidates',[])
    references={(c['interface_id'],c['receiver'],c['hole_face']) for c in candidates}
    rows=[r for r in measured_fits if (r.get('interface_id'),r.get('submitted',{}).get('hole_occurrence'),
          r.get('hole_face',{}).get('face')) in references and r.get('submitted',{}).get('shaft_occurrence')==occurrence]
    declarations=[r.get('submitted',{}).get('threaded_hole_representation') for r in rows]
    kinds={k for k in declarations if isinstance(k,str)}
    if any(not isinstance(k,str) for k in declarations):kinds.add('invalid')
    if len(kinds)!=1 or next(iter(kinds),None) not in REPRESENTATIONS:
        return dict(**finding(False,'Receiving-cylinder thread representation is missing or ambiguous; pre-drill and finished STI diameters cannot be interchanged'),**context)
    kind=next(iter(kinds));context['threaded_hole_representation']=kind
    nominal=dimensions.get(kind);low=dimensions.get(kind+'_min');high=dimensions.get(kind+'_max')
    if any(x is not None for x in (low,high)):
        if not all(positive(x) for x in (low,high)) or low>high:
            return dict(**finding(False,'Complete finite ordered source interval for '+kind+' is missing'),**context)
        if nominal is not None and (not positive(nominal) or not low<=nominal<=high):
            return dict(**finding(False,'Retrieved nominal value conflicts with its source interval for '+kind),**context)
        allowance=32*max(math.ulp(x) for x in (actual_hole,low,high))
        context.update(catalog_interval_mm=[low,high],roundoff_allowance_mm=allowance)
    elif positive(nominal):
        # Existing nominal catalog-to-CAD correspondence screen, not a physical
        # manufacturing tolerance. Explicit supplier limits are never widened.
        low=high=nominal;allowance=.05
        context.update(catalog_mm=nominal,comparison_allowance_mm=allowance)
    else:
        return dict(**finding(False,'Independently retrieved '+kind+' is missing; a drill or unspecified prepared-hole diameter is insufficient'),**context)
    ok=low-allowance<=actual_hole<=high+allowance
    return dict(**finding(ok,'Measured receiving cylinder matches the specified finished STI representation' if ok else
                          'Measured receiving cylinder is outside the selected finished STI diameter screen',not ok),**context,
                scope='Dimensional correspondence only; actual thread formation, preparation, retention and installation remain separate')
