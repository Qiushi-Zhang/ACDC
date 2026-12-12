"""Classify supplied unilateral rows before independent surface acceptance.

An open row carries zero force; its obsolete source normal cone is not an
active law. This does NOT certify separation: every result requires a separate
whole-surface collision check, including other parts of already active pairs.
Closed rows still need unchanged current finite geometry and both normal cones.
"""
import numpy as np


def classify_rows(contacts,q,kept,*,gap_tolerance_mm=1e-9):
    if not np.isfinite(gap_tolerance_mm) or gap_tolerance_mm<=0:raise ValueError('Explicit positive gap tolerance required')
    kept=set(kept)
    if any(not isinstance(i,(int,np.integer)) or i<0 or i>=len(contacts) for i in kept):raise ValueError('Original kept row IDs required')
    closed=[];opened=[]
    for i,c in enumerate(contacts):
        r=c.evaluate(q,trial=True);values=np.asarray(r['values_mm'])
        if values.shape!=(1,) or not np.isfinite(values).all():raise ValueError('One finite signed gap required')
        g=float(values[0])
        if g < -gap_tolerance_mm or (i in kept and abs(g)>gap_tolerance_mm):raise ValueError('Known signed inequalities or kept row violated')
        if g>gap_tolerance_mm:
            opened.append(dict(index=i,gap_mm=g,normal_force_must_be_zero=True,old_normal_cone_is_not_an_active_law=True,whole_surface_separation_unverified=True));continue
        final=c.evaluate(q)
        if abs(float(final['values_mm'][0])-g)>1e-12 or final.get('algebraic_trial_only') or not final.get('source_cone_verified'):raise ValueError('Closed row lacks consistent physical normal proof')
        if not(final.get('finite_patch_verified') or (final.get('both_finite_edges_verified') and final.get('target_cone_verified'))):raise ValueError('Closed row lacks current finite feature proof')
        closed.append(dict(index=i,gap_mm=g,current_finite_geometry_verified=True))
    return dict(status='SUPPLIED_ROW_CLASSIFICATION_REQUIRES_SURFACE_CHECK',closed=closed,open=opened,all_known_signed_inequalities_checked=True,whole_surface_nonpenetration_certified=False,other_body_collision_certified=False,material_equilibrium=False,physical_strength=None)
