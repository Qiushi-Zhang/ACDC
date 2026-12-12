"""Bounded programmatic outer reconciliation of an unaccepted mode root.

This turns a rejected search-root diagnostic into a separately labeled
INITIALIZATION PROPOSAL. It never skips the rejected event and calls the path
valid. Known rows are preserved and explicitly reselected. New directed
precursors are independently rechecked; failed ones remain in the audit and
are never installed as forces. A full material initialization/rebuild and
whole-volume checks are still required before using this proposal as a seed.
"""
from dataclasses import dataclass
import copy
import time
import numpy as np
from .algebraic_contact_mode import AlgebraicContactMode, RejectedModeRoot
from .rigid_branch_transition import rebuild
from .contact_release import classify_rows
from .volume_separation import digest


@dataclass(frozen=True)
class OuterModeCandidate:
    state: np.ndarray
    contacts: tuple
    identities: tuple
    installed_candidate_indices: tuple
    report: dict


def reconcile(branch, root, candidates, known_identities, candidate_identities,
              searches, *, deadline, maximum_rows=2048, maximum_candidates=1024):
    if type(branch) is not AlgebraicContactMode or type(root) is not RejectedModeRoot:
        raise ValueError('Explicit algebraic branch and preserved rejected root required')
    if not np.isfinite(deadline) or time.monotonic() >= min(deadline,branch.deadline):
        raise TimeoutError('Outer reconciliation deadline')
    deadline=min(deadline,branch.deadline)
    candidates=tuple(candidates);known_identities=tuple(known_identities);candidate_identities=tuple(candidate_identities)
    identities=known_identities+candidate_identities
    if (not isinstance(maximum_rows,int) or maximum_rows<1 or not isinstance(maximum_candidates,int)
        or maximum_candidates<1 or len(candidates)>maximum_candidates or len(branch.contacts)+len(candidates)>maximum_rows
        or len(known_identities)!=len(branch.contacts) or len(candidate_identities)!=len(candidates)
        or len(set(identities))!=len(identities) or not all(isinstance(v,str) and v for v in identities)):
        raise ValueError('Bounded complete original and candidate identities required')
    q=np.array(root.state,float,copy=True);q0=branch.q.copy();tol=branch.tolerance
    if q.shape!=q0.shape or not np.isfinite(q).all():raise ValueError('Complete finite rejected state required')
    fixed={int(i):q0[i] for i in np.setdiff1d(np.arange(len(q0)),branch.free)}
    if any(q[i]!=v for i,v in fixed.items()):raise ValueError('Original fixed coordinates changed')
    B,g=branch.original(q);C,cg=branch.contact_matrix(q,trial=True)
    if (np.max(abs(g),initial=0)>tol or np.min(cg,initial=0)<-tol
        or np.max(abs(cg[branch.kept]),initial=0)>tol):
        raise ValueError('Original nonlinear equations/known signed inequalities not satisfied')
    gaps=[]
    for candidate in candidates:
        if time.monotonic()>=deadline:raise TimeoutError('Outer reconciliation deadline')
        v=np.asarray(candidate.evaluate(q,trial=True)['values_mm'])
        if v.shape!=(1,) or not np.isfinite(v).all():raise ValueError('Complete finite candidate gap required')
        gaps.append(float(v[0]))
    gaps=np.asarray(gaps);selected=np.flatnonzero(abs(gaps)<=tol)
    if (not len(selected) or np.min(gaps,initial=0)<-tol
        or root.diagnostic.get('selected_indices')!=selected.tolist()):
        raise ValueError('Rejected root envelope identities/gaps no longer agree')
    saved=np.asarray(root.diagnostic.get('candidate_gaps_mm'),float)
    if saved.shape!=gaps.shape or not np.isfinite(saved).all() or np.max(abs(saved-gaps),initial=0)>1e-12:
        raise ValueError('Rejected root candidate differential binding changed')
    def bilateral(state):
        J,values=branch.original(state);return dict(values_mm=values,jacobian=J)
    rebuilt,transition=rebuild(branch.contacts,known_identities,q,bilateral,fixed,searches,
        deadline=deadline,gap_tolerance_mm=tol,max_rows=maximum_rows)
    additions=[];checks=[]
    for i in selected:
        if time.monotonic()>=deadline:raise TimeoutError('Outer reconciliation deadline')
        candidate=candidates[i]
        try:
            final=candidate.evaluate(q)
            if (abs(float(final['values_mm'][0])-gaps[i])>1e-12 or final.get('algebraic_trial_only')
                or not final.get('source_cone_verified')):
                raise ValueError('Current candidate lacks unchanged source-cone proof')
            if not (final.get('finite_patch_verified') or
                    (final.get('both_finite_edges_verified') and final.get('target_cone_verified'))):
                raise ValueError('Current candidate lacks original finite feature proof')
            additions.append(int(i));checks.append(dict(index=int(i),identity=candidate_identities[i],
                physical_feature_valid=True,installed_in_supplied_inventory_only=True))
        except ValueError as e:
            checks.append(dict(index=int(i),identity=candidate_identities[i],physical_feature_valid=False,
                installed_in_supplied_inventory_only=False,reason=str(e)))
    contacts=rebuilt+tuple(candidates[i] for i in additions)
    kept_ids=known_identities+tuple(candidate_identities[i] for i in additions)
    classification=classify_rows(contacts,q,[],gap_tolerance_mm=tol)
    if not np.array_equal(branch.q,q0):raise ValueError('Original branch seed changed')
    q.flags.writeable=False
    report=dict(status='OUTER_RECONCILED_INITIALIZATION_PROPOSAL_ONLY',original_seed_sha256=digest(q0),
        rejected_root_sha256=digest(q),original_rejection=copy.deepcopy(root.diagnostic),
        transition=transition,candidate_checks=checks,installed_candidate_indices=additions,
        all_original_identities=list(known_identities),retained_identities=list(kept_ids),
        uninstalled_precursor_indices=[v['index'] for v in checks if not v['physical_feature_valid']],
        closed_supplied_rows=len(classification['closed']),open_supplied_rows=len(classification['open']),
        all_original_bilateral_rows=len(B),original_branch_unchanged=True,
        requires_full_material_initialization=True,requires_current_material_branch_rebuild=True,
        requires_complete_whole_volume_audit=True,accepted_material_seed=False,
        global_first_contact_certified=False,continuous_path_certified=False,
        complete_contact_manifold=False,material_equilibrium=False,physical_strength=None)
    return OuterModeCandidate(q,contacts,kept_ids,tuple(additions),report)
