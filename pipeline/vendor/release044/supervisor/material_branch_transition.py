"""Transactional outer migration/release of a supplied MATERIAL branch.

All old features remain in the inventory. Open old features retain their exact
original algebraic row and require zero force plus a complete current volume
proof; their obsolete cones are never asserted valid. Closed and new features
are independently selected on current original facets/edges. No Newton row is
silently changed. This is discrete initialization, not manifold completeness,
equilibrium, a continuous trajectory, or a finite gear-law implementation.
"""
import copy
import time
import numpy as np
from .material_contact_branch import SuppliedMaterialBranch
from .material_release import MaterialReleaseValidator
from .sparse_unilateral import material_row
from .volume_separation import digest


def rebuild(previous, state, additions=(), *, deadline, maximum_rows=2048):
    if type(previous) is not SuppliedMaterialBranch:
        raise ValueError('Original supplied material branch required')
    if not np.isfinite(deadline) or time.monotonic() >= deadline:
        raise TimeoutError('Material branch transition deadline')
    u=np.array(state,float,copy=True)
    if u.shape!=(previous.adapter.size,) or not np.isfinite(u).all():
        raise ValueError('Complete finite original material state required')
    if not isinstance(maximum_rows,int) or maximum_rows<1:
        raise ValueError('Bounded explicit material inventory required')
    old=copy.deepcopy(previous.bindings);new=copy.deepcopy(list(additions));bindings=old+new
    if len(bindings)>maximum_rows:raise ValueError('Material transition row cap')
    identities=[b.get('id') for b in bindings]
    if any(not isinstance(v,str) or not v for v in identities) or len(set(identities))!=len(identities):
        raise ValueError('Unique preserved and added feature identities required')
    if len(old)!=len(previous.contacts) or len(old)!=len(previous.selected):
        raise ValueError('Original material branch inventory changed')
    tol=previous.gap_tolerance_mm;retained={};closed=[];old_rows={}
    for i,(binding,contact) in enumerate(zip(old,previous.contacts)):
        if time.monotonic()>=deadline:raise TimeoutError('Material branch transition deadline')
        if contact.id!=binding['id']:raise ValueError('Original feature identity changed')
        row=material_row(contact,u,trial=True);gap=float(row['values_mm'][0]);old_rows[contact.id]=row
        if gap < -tol:raise ValueError('Original supplied inequality is penetrating')
        if gap>tol:retained[contact.id]=(contact,previous.selected[i],gap)
        else:closed.append(binding)
    # Constructor replays current whole target-facet selection and original
    # source/target normal cones for EVERY closed/new row. An unsupported mode
    # aborts the transaction; nothing is removed from the previous branch.
    result=SuppliedMaterialBranch(previous.adapter,closed+new,u,deadline=deadline,
                                  gap_tolerance_mm=tol)
    fresh={c.id:(c,s) for c,s in zip(result.contacts,result.selected)}
    result.bindings=bindings
    result.contacts=[];result.selected=[];transitions=[]
    for binding in bindings:
        identity=binding['id']
        if identity in retained:
            contact,selected,gap=retained[identity];kind='OPEN_ORIGINAL_ROW_RETAINED'
        else:
            contact,selected=fresh[identity];gap=float(contact.evaluate(u)['gap_mm'])
            kind='NEW_CURRENT_FEATURE' if identity not in old_rows else 'CLOSED_CURRENT_FEATURE_RESELECTED'
        result.contacts.append(contact);result.selected.append(selected)
        before=old_rows.get(identity)
        transitions.append(dict(id=identity,kind=kind,gap_mm=gap,
            original_columns=None if before is None else before['columns'].tolist(),
            current_columns=contact.columns.tolist(),
            explicit_column_migration=before is not None and not np.array_equal(before['columns'],contact.columns),
            obsolete_open_cone_claimed_valid=False))
    result.release_validator=MaterialReleaseValidator(result.contacts,gap_tolerance_mm=tol)
    pair_proofs={};release_proofs=[]
    rows=result.final_rows(u)
    for binding,contact,row in zip(bindings,result.contacts,rows):
        if time.monotonic()>=deadline:raise TimeoutError('Material branch transition deadline')
        # Every represented pair is checked, including pairs with only closed
        # rows. Unsupported/unrepresented pairs stay explicit in coverage().
        key=(contact.source.offset,contact.target.offset)
        if key not in pair_proofs:
            pair_proofs[key]=dict(source_body=binding['source_body'],target_body=binding['target_body'],
                proof=result.release_validator.pair_volume_proof(u,contact.source,contact.target,deadline))
        if row['values_mm'][0]>tol:
            cert=result.release_validator.validate(u,row,0.,deadline,tol)
            release_proofs.append(dict(id=cert['id'],gap_mm=cert['gap_mm'],normal_force_required_N=0.,
                old_cone_not_claimed_valid=True,pair_key=list(key)))
    # Rebuilding is not a solver step; preserve ALL original ideal equations
    # and boundary values at the proposed state, without projecting them here.
    bilateral=result.diagnostic_bilateral(u)
    maximum=max((float(np.max(abs(r['values_mm']))) for r in bilateral),default=0.)
    if maximum>tol:raise ValueError('Original nonlinear bilateral equations are not closed')
    if any(u[i]!=v for i,v in result.adapter.prescribed.items()):
        raise ValueError('Original prescribed material coordinates changed')
    if time.monotonic()>=deadline:raise TimeoutError('Material branch transition deadline')
    result.transition_report=dict(status='SUPPLIED_MATERIAL_OUTER_BRANCH_GEOMETRY_VERIFIED',
        current_state_sha256=digest(u),old_rows=len(old),added_rows=len(new),preserved_ids=identities,
        transitions=transitions,open_rows=len(release_proofs),closed_rows=len(rows)-len(release_proofs),
        release_proofs=release_proofs,pair_volume_proofs=list(pair_proofs.values()),
        original_bilateral_rows=sum(len(r['values_mm']) for r in bilateral),maximum_bilateral_gap_mm=maximum,
        original_reference_geometry_unchanged=True,previous_branch_unchanged=True,
        all_original_material_coordinates_retained=True,all_represented_pairs_nonpenetrating=True,
        all_unsupported_pairs_checked=False,complete_contact_manifold=False,
        zero_open_force_is_requirement_not_solved_reaction=True,physical_equilibrium=False,
        continuous_path_certified=False,physical_strength=None,acceptance_complete=False)
    return result
