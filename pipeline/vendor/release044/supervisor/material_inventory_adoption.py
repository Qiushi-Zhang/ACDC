"""Explicit adoption of current positive-gap material vertex candidates.

Inventory reports propose identities only. Reference/current hashes bind the
proposal; strict current facet/normal-cone selection, all original equations
and whole represented-pair volumes are independently replayed by rebuild.
Positive-gap rows require exactly zero force. No model-completeness, motion,
equilibrium or strength conclusion follows from this transaction.
"""
import copy
import time
import numpy as np
from .material_contact_branch import SuppliedMaterialBranch
from .material_branch_transition import rebuild
from .volume_separation import digest


def adopt_inactive_vertices(previous, state, scopes, *, deadline,
                            maximum_scopes=128, maximum_added=256):
    if type(previous) is not SuppliedMaterialBranch:
        raise ValueError('Original supplied material branch required')
    if (not np.isfinite(deadline) or type(maximum_scopes) is not int or maximum_scopes<1
            or type(maximum_added) is not int or maximum_added<1):
        raise ValueError('Finite explicit adoption bounds required')
    def check():
        if time.monotonic()>=deadline:raise TimeoutError('Material inventory adoption deadline')
    check();u=np.asarray(state,float)
    if u.shape!=(previous.adapter.size,) or not np.isfinite(u).all():
        raise ValueError('Complete finite material state required')
    scopes=copy.deepcopy(list(scopes))
    if not scopes or len(scopes)>maximum_scopes:raise ValueError('Material inventory scope cap')
    state_hash=digest(u);known={(b['coupling'],b['source_body'],b['target_body'],b['source_vertex'])
        for b in previous.bindings if b['kind']=='vertex_face'}
    seen_scopes=set();seen_features=set();additions=[];expected=[];skipped=[];closed=[]
    for scope in scopes:
        check();pair,A,B=scope['coupling'],scope['source_body'],scope['target_body']
        key=(pair,A,B)
        if key in seen_scopes:raise ValueError('Repeated material inventory scope')
        seen_scopes.add(key);r=scope['report']
        if r['current_state_sha256']!=state_hash:raise ValueError('Stale current material state binding')
        bodies=[previous._boundary(A),previous._boundary(B)]
        for field,actual in [
            ('reference_coordinates_sha256',[digest(b.surface.positions) for b in bodies]),
            ('original_connectivity_sha256',[digest(b.tets) for b in bodies]),
            ('original_faces_sha256',[digest(b.surface.faces) for b in bodies])]:
            if r[field]!=actual:raise ValueError('Original material inventory binding changed')
        for name,b in zip(['source','target'],bodies):
            actual=digest(b.positions(u,np.arange(len(b.surface.positions))))
            if r[name+'_current_coordinates_sha256']!=actual:
                raise ValueError('Current body coordinate binding changed')
        for row in r['selections']:
            check();feature=key+(int(row['vertex']),)
            if feature in seen_features:raise ValueError('Repeated original material vertex proposal')
            seen_features.add(feature)
            if feature in known:skipped.append(dict(feature=feature,id=row['id']));continue
            if not np.isfinite(row['gap_mm']):raise ValueError('Finite candidate gap required')
            if row['gap_mm']<=previous.gap_tolerance_mm:
                closed.append(dict(feature=feature,id=row['id'],gap_mm=row['gap_mm']));continue
            additions.append(dict(id=row['id'],coupling=pair,source_body=A,target_body=B,
                                  kind='vertex_face',source_vertex=int(row['vertex'])))
            expected.append(row)
            if len(additions)>maximum_added:raise ValueError('Material added-feature cap')
    if not additions:raise ValueError('No new inactive material vertices; no repeated no-progress rebuild')
    result=rebuild(previous,u,additions,deadline=deadline)
    count=len(previous.contacts)
    for c,w in zip(result.contacts[count:],expected):
        actual=c.evaluate(u)
        if (c.face!=w['target_face'] or not np.array_equal(actual['columns'],w['columns'])
                or abs(actual['gap_mm']-w['gap_mm'])>1e-12
                or actual['gap_mm']<=previous.gap_tolerance_mm):
            raise ValueError('Current feature replay differs from inactive proposal')
    if digest(u)!=state_hash:raise ValueError('Material state mutated during adoption')
    check()
    result.inventory_adoption_report=dict(
        status='INACTIVE_MATERIAL_VERTICES_REPLAYED_AND_ADDED_TO_SUPPLIED_BRANCH',
        current_state_sha256=state_hash,scope_count=len(scopes),added_rows=len(additions),
        added_ids=[r['id'] for r in additions],skipped_existing_vertices=skipped,
        new_closed_vertices_not_adopted=closed,normal_force_required_N=0.,
        original_rows_retained=count,current_state_unchanged=True,
        previous_branch_unchanged=True,complete_contact_manifold=False,
        equilibrium_solved=False,continuous_path_certified=False,physical_strength=None)
    return result
