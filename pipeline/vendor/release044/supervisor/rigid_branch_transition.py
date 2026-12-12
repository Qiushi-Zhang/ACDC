"""Transactional OUTER patch migration for supplied rigid search rows only.

Every original row and bilateral equation remains. Open rows keep the literal
old algebraic map; they require zero force and a separate whole-volume proof.
This API never returns an accepted material branch or a physical trajectory.
"""
import time
import numpy as np
from .rigid_patch_contact import RigidVertexPatch
from .rigid_surface_search import RigidSurfaceSearch
from .contact_release import classify_rows


def rebuild(contacts, identities, q, bilateral, prescribed, searches, *, deadline,
            gap_tolerance_mm=1e-9, max_rows=2048):
    contacts=tuple(contacts); identities=tuple(identities); state=np.asarray(q,float)
    if (not isinstance(max_rows,int) or max_rows < 1 or len(contacts)>max_rows or len(contacts)!=len(identities)
        or len(set(identities))!=len(identities) or not all(isinstance(v,str) and v for v in identities)
        or state.ndim!=1 or not np.isfinite(state).all() or not np.isfinite(gap_tolerance_mm) or gap_tolerance_mm<=0):
        raise ValueError('Bounded complete original row inventory and finite state required')
    if time.monotonic()>=deadline: raise TimeoutError('Rigid outer branch deadline')
    if any(state[int(i)]!=v for i,v in prescribed.items()): raise ValueError('Original fixed coordinates changed')
    before=bilateral(state); gaps=np.asarray(before['values_mm'])
    if not np.isfinite(gaps).all() or (len(gaps) and np.max(abs(gaps))>gap_tolerance_mm):
        raise ValueError('Original nonlinear bilateral equations not satisfied')
    result=[]; transitions=[]
    for i,old in enumerate(contacts):
        if time.monotonic()>=deadline: raise TimeoutError('Rigid outer branch deadline')
        row=old.evaluate(state,trial=True); g=np.asarray(row['values_mm'])
        if g.shape!=(1,) or not np.isfinite(g).all() or g[0]<-gap_tolerance_mm:
            raise ValueError('Original known signed inequality violated')
        record=dict(index=i,identity=identities[i],old_gap_mm=float(g[0]))
        if g[0]>gap_tolerance_mm:
            new=old; record.update(kind='OPEN_ORIGINAL_ROW_RETAINED',normal_force_must_be_zero=True,
                obsolete_source_cone_not_asserted=True,whole_volume_separation_still_required=True)
        elif type(old) is RigidVertexPatch:
            search=searches.get(i)
            if type(search) is not RigidSurfaceSearch: raise ValueError('Bound whole original target search required')
            selected,report=search.select(state,old.source_vertex,identity=identities[i],deadline=deadline,preferred=old)
            if selected is None: raise ValueError('Closed current target reselection failed: '+report['status'])
            new=selected.contact; actual=new.evaluate(state)
            if abs(float(actual['values_mm'][0]))>gap_tolerance_mm:
                raise ValueError('Reselected original surface is not closed')
            record.update(kind='CLOSED_ORIGINAL_PATCH_RETAINED' if new is old else 'EXPLICIT_ORIGINAL_FACET_MIGRATION',
                old_target_face=old.target_face,new_target_face=new.target_face,selection=report,
                normal_change=float(np.linalg.norm(actual['normal']-row['normal'])),
                jacobian_max_change=float(np.max(abs(actual['jacobian']-row['jacobian']))))
        else:
            classify_rows([old],state,[],gap_tolerance_mm=gap_tolerance_mm)
            new=old;record['kind']='CLOSED_OTHER_ORIGINAL_FEATURE_RETAINED'
        result.append(new);transitions.append(record)
    after=bilateral(state)
    if not np.array_equal(before['values_mm'],after['values_mm']): raise ValueError('Original bilateral equations changed')
    classification=classify_rows(result,state,[],gap_tolerance_mm=gap_tolerance_mm)
    return tuple(result),dict(status='SUPPLIED_RIGID_OUTER_RESELECTION_ONLY',transitions=transitions,
        original_bilateral_rows=len(gaps),maximum_bilateral_gap_mm=float(np.max(abs(gaps),initial=0)),
        original_fixed_coordinates=len(prescribed),all_original_row_identities_retained=True,
        closed_rows=len(classification['closed']),open_rows=len(classification['open']),
        whole_volume_nonpenetration_certified=False,continuous_path_certified=False,
        accepted_material_initialization=False,material_equilibrium=False,physical_strength=None)
