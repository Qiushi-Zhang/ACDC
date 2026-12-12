"""Measure planar stop patches; never infer ownership from declared rigid groups.

Groups only limit the candidate search. Overlap is admissible here only inside
an independently measured cylindrical fit corridor, whose installation screen
must subsequently pass before the contact can be used by rigid_connectivity.
"""
import numpy as np
from cylindrical_seats import full_cylinder,pair_frame


def audit(groups, measured_fits, shapes):
    import FreeCAD as A
    import Part
    corridors = {}
    for fit in measured_fits:
        d = fit.get('submitted', {}); a, b = d.get('hole_occurrence'), d.get('shaft_occurrence')
        h, s = fit.get('hole_face', {}), fit.get('shaft_face', {})
        if not full_cylinder(h) or not full_cylinder(s): continue
        if h.get('orientation') != 'Reversed' or s.get('orientation') != 'Forward': continue
        frame=pair_frame(h,s)
        if frame is None:continue
        lo,hi=frame['axial_interval_mm']
        if hi <= lo or s['Radius'] <= h['Radius']: continue
        p = A.Vector(*frame['origin_mm']);axis=A.Vector(*frame['axis'])
        band = Part.makeCylinder(s['Radius'], hi-lo, p,axis).cut(Part.makeCylinder(h['Radius'], hi-lo, p,axis))
        corridors.setdefault(frozenset((a,b)), []).append((fit['interface_id'], band))
    pairs = set()
    for ids in groups.values():
        ids = sorted(set(ids) & set(shapes))
        for i, a in enumerate(ids):
            for b in ids[i+1:]: pairs.add((a,b))
    results = []
    for a,b in sorted(pairs):
        sa,sb = shapes[a],shapes[b]
        ba,bb=sa.BoundBox,sb.BoundBox
        if any(getattr(ba,k+'Min')>getattr(bb,k+'Max')+1e-6 or getattr(bb,k+'Min')>getattr(ba,k+'Max')+1e-6 for k in ['X','Y','Z']):continue
        if sa.distToShape(sb)[0] > 1e-6: continue
        common = sa.common(sb); remainder = common; used = []
        for identity,band in corridors.get(frozenset((a,b)), []):
            if common.common(band).Volume > 1e-8:
                remainder = remainder.cut(band); used.append(identity)
        row = dict(a=a,b=b,overlap_volume_mm3=common.Volume,
                   uncovered_overlap_volume_mm3=remainder.Volume,requires_screened_fits=used,patches=[])
        if remainder.Volume > 1e-6:
            row.update(status='MODEL_INAPPLICABLE',reason='Solid overlap outside measured fit corridors')
            results.append(row); continue
        for ai,af in enumerate(sa.Faces,1):
            if type(af.Surface).__name__ != 'Plane': continue
            an = af.normalAt(*af.Surface.parameter(af.CenterOfMass))
            for bi,bf in enumerate(sb.Faces,1):
                if type(bf.Surface).__name__ != 'Plane': continue
                bn = bf.normalAt(*bf.Surface.parameter(bf.CenterOfMass))
                if an.dot(bn) > -1+1e-7: continue
                patch = af.common(bf)
                if patch.Area > 1e-6:
                    row['patches'].append(dict(faces=[ai,bi],area_mm2=patch.Area,normal_from_a=list(an)))
        row['status'] = 'MEASURED' if row['patches'] else 'NO_PLANAR_STOP'
        results.append(row)
    return dict(method='measured-opposed-planar-stops-v1',contacts=results,
                scope='Candidate geometric patches only. Group declarations do not establish ownership; fit screens and independent connectivity are required.')
