"""Bounded OUTER initialization search, deliberately without a seed commit API.

Rigid states remain algebraic search surrogates, including after a rejected
directed precursor is reconciled. Every root and failure stays in the trace.
Neither successive proposals nor a balanced supplied rigid cone certify a
material state, intervening trajectory, complete contact law or strength.
"""
from dataclasses import dataclass
import copy
import time
import numpy as np
from .algebraic_contact_mode import AlgebraicContactMode, envelope_mode, RejectedModeRoot
from .outer_mode_reconciliation import reconcile
from .rigid_branch_transition import rebuild
from .volume_separation import digest


@dataclass(frozen=True)
class ForecastBatch:
    contacts: tuple
    identities: tuple
    scopes: tuple
    seed_sha256: str
    endpoint_sha256: str
    evidence: tuple
    bindings: tuple


@dataclass(frozen=True)
class Discovery:
    state: np.ndarray
    contacts: tuple
    identities: tuple
    states: tuple
    report: dict


def _frozen(q):
    v=np.array(q,float,copy=True);v.flags.writeable=False;return v


def discover(bilateral, contacts, identities, initial, free, drive, forecast, searches,
             expected_scopes, *, deadline, maximum_chord, maximum_steps=8,
             maximum_rows=2048, maximum_candidates=1024, maximum_no_progress=4,
             maximum_precursor_repeats=2, maximum_projection_attempts=5):
    """Search callback covers every declared scope, but does NOT prove CCD.

    forecast(q, endpoint, contacts, identities, deadline) returns a hash-bound
    ForecastBatch. searches(contacts, identities) supplies whole-target searches
    for explicit outer migration. Callbacks cannot authorize material commits.
    Failed discovery stops; it is never silently retried past a failed root.
    """
    limits=(maximum_steps,maximum_rows,maximum_candidates,maximum_no_progress,maximum_precursor_repeats,maximum_projection_attempts)
    if (any(type(v) is not int or v<1 for v in limits) or maximum_steps>64
        or not np.isfinite([deadline,maximum_chord]).all() or not 0<maximum_chord<=1):
        raise ValueError('Explicit finite bounded outer discovery limits required')
    if time.monotonic()>=deadline:raise TimeoutError('Outer discovery deadline')
    q=_frozen(initial);initial_hash=digest(q);cs=tuple(contacts);ids=tuple(identities)
    scopes=tuple(expected_scopes);free=np.array(free,int,copy=True)
    if (q.ndim!=1 or not np.isfinite(q).all() or len(cs)!=len(ids) or len(cs)>maximum_rows
        or len(set(ids))!=len(ids) or not all(isinstance(v,str) and v for v in ids)
        or not scopes or len(set(scopes))!=len(scopes) or not all(isinstance(v,str) and v for v in scopes)):
        raise ValueError('Complete unique original feature and declared scope identities required')
    initial_ids=ids;states=[q];steps=[];seen=set();repeats={};idle=0
    stop='STEP_CAP';last_force=None
    for index in range(maximum_steps):
        record=dict(index=index,seed_sha256=digest(q),known_identities=list(ids),
                    material_seed_committed=False,continuous_path_certified=False)
        steps.append(record)
        try:
            if time.monotonic()>=deadline:raise TimeoutError('Outer discovery deadline')
            mode=AlgebraicContactMode(bilateral,cs,q,free,drive,deadline)
            # Full rows, unmodified free coordinates and original load are
            # replayed on every mode; minimum norm is not a physical gauge.
            record['initial_classification']=mode.validate(q)
            record['supplied_force_certificate']=copy.deepcopy(mode.certificate)
            last_force=float(mode.certificate['equilibrium_residual_norm_N'])
            if mode.certificate['status']=='BALANCED_SUPPLIED_CONTACT_CONE':
                stop=record['status']='BALANCED_SUPPLIED_RIGID_CONE_ONLY';break
            fingerprint=(digest(q),ids)
            if fingerprint in seen:stop=record['status']='REPEATED_SEARCH_STATE';break
            seen.add(fingerprint)
            # Bounded shortening of a failed algebraic endpoint is permitted
            # BEFORE forecasting/root selection. Every rejected trial stays
            # in the trace; a failed physical root is never stepped over.
            record['projection_attempts']=[]
            for attempt in range(maximum_projection_attempts):
                length=maximum_chord*(.5**attempt)
                try:
                    end=_frozen(mode.algebraic_at(length))
                    record['projection_attempts'].append(dict(chord_parameter=length,status='ALGEBRAIC_ENDPOINT_ONLY'))
                    break
                except ValueError as error:
                    record['projection_attempts'].append(dict(chord_parameter=length,status='REJECTED_ALGEBRAIC_TRIAL',reason=str(error)))
                    if attempt+1==maximum_projection_attempts:raise
            record['algebraic_endpoint_state_index']=len(states);states.append(end)
            batch=forecast(q,end,cs,ids,deadline)
            if type(batch) is not ForecastBatch:raise ValueError('Bound complete forecast batch required')
            candidates=tuple(batch.contacts);candidate_ids=tuple(batch.identities)
            record['forecast']=dict(scopes=list(batch.scopes),seed_sha256=batch.seed_sha256,
                endpoint_sha256=batch.endpoint_sha256,evidence=copy.deepcopy(batch.evidence),
                identities=list(candidate_ids),bindings=copy.deepcopy(batch.bindings))
            if (batch.seed_sha256!=digest(q) or batch.endpoint_sha256!=digest(end)
                or tuple(batch.scopes)!=scopes or len(batch.evidence)!=len(scopes)
                or any(v.get('coupling')!=s for s,v in zip(scopes,batch.evidence))
                or len(candidates)!=len(candidate_ids) or len(candidates)!=len(batch.bindings)
                or len(candidates)>maximum_candidates or len(cs)+len(candidates)>maximum_rows
                or len(set(ids+candidate_ids))!=len(ids)+len(candidate_ids)
                or not all(isinstance(v,str) and v for v in candidate_ids)):
                raise ValueError('Incomplete, stale, duplicate or unbounded forecast bindings')
            if time.monotonic()>=deadline:raise TimeoutError('Outer discovery deadline')
            search_map=searches(cs,ids)
            installed=();invalid=();transition=None
            if candidates:
                try:
                    proposed,event=envelope_mode(mode,candidates,length)
                    record['root_event']=copy.deepcopy(event)
                    record['root_state_index']=len(states);states.append(_frozen(proposed))
                    installed=tuple(event['selected_indices'])
                    # The envelope independently validated every selected
                    # feature and old closed row; no rejected root is skipped.
                    next_cs=cs+tuple(candidates[i] for i in installed)
                    next_ids=ids+tuple(candidate_ids[i] for i in installed)
                    record['root_rejected']=False
                except RejectedModeRoot as root:
                    proposed=root.state;record['root_rejected']=True
                    record['root_event']=copy.deepcopy(root.diagnostic)
                    record['rejected_root_state_index']=len(states)
                    states.append(_frozen(root.state))
                    candidate=reconcile(mode,root,candidates,ids,candidate_ids,search_map,
                        deadline=deadline,maximum_rows=maximum_rows,maximum_candidates=maximum_candidates)
                    record['reconciliation']=copy.deepcopy(candidate.report)
                    next_cs=candidate.contacts;next_ids=candidate.identities
                    installed=candidate.installed_candidate_indices
                    invalid=tuple(candidate_ids[i] for i in candidate.report['uninstalled_precursor_indices'])
                    transition=candidate.report['transition']
            else:
                proposed=end
                B,g=mode.original(proposed);C,cg=mode.contact_matrix(proposed,trial=True)
                if (np.max(abs(g),initial=0)>mode.tolerance or np.min(cg,initial=0)<-mode.tolerance
                    or np.max(abs(cg[mode.kept]),initial=0)>mode.tolerance):
                    raise ValueError('Original algebraic equations or known inequalities failed')
                def original(v):
                    J,g=mode.original(v);return dict(jacobian=J,values_mm=g)
                fixed={int(i):q[i] for i in np.setdiff1d(np.arange(len(q)),free)}
                next_cs,transition=rebuild(cs,ids,proposed,original,fixed,search_map,
                    deadline=deadline,max_rows=maximum_rows,gap_tolerance_mm=mode.tolerance)
                next_ids=ids
                record['root_event']=dict(status='NO_SUPPLIED_BRACKET_ENDPOINT_PROPOSAL',
                    chord_parameter=length,global_first_contact_certified=False)
            if (tuple(next_ids[:len(ids)])!=ids or not np.array_equal(mode.q,q)
                or digest(states[0])!=initial_hash):raise ValueError('Original features or search seed changed')
            fixed=np.setdiff1d(np.arange(len(q)),free)
            if not np.array_equal(np.asarray(proposed)[fixed],q[fixed]):raise ValueError('Original fixed coordinates changed')
            if time.monotonic()>=deadline:raise TimeoutError('Outer discovery deadline')
            # Constructing the next mode independently replays all equations,
            # current closed guards, open zero-force rules and supplied forces.
            next_mode=AlgebraicContactMode(bilateral,next_cs,proposed,free,drive,deadline)
            record['final_classification']=next_mode.validate(proposed)
            record['final_supplied_force_certificate']=copy.deepcopy(next_mode.certificate)
            last_force=float(next_mode.certificate['equilibrium_residual_norm_N'])
            migration=[] if transition is None else [v['index'] for v in transition['transitions']
                if v['kind']=='EXPLICIT_ORIGINAL_FACET_MIGRATION']
            if transition is not None:record['transition']=copy.deepcopy(transition)
            record.update(status='UNACCEPTED_SEARCH_PROPOSAL_ONLY',installed_candidate_indices=list(installed),
                migrated_indices=migration,invalid_precursor_identities=list(invalid))
            q=_frozen(proposed);cs=tuple(next_cs);ids=tuple(next_ids)
            record['proposal_state_index']=len(states);states.append(q)
            record['proposal_sha256']=digest(q)
            for identity in invalid:repeats[identity]=repeats.get(identity,0)+1
            idle=0 if installed or migration else idle+1
            record['consecutive_no_feature_progress']=idle
            record['rejected_precursor_repeat_counts']={v:repeats[v] for v in invalid}
            if any(repeats[v]>=maximum_precursor_repeats for v in invalid):
                stop='REPEATED_REJECTED_PRECURSOR_CAP';break
            if idle>=maximum_no_progress:stop='NO_FEATURE_PROGRESS_CAP';break
            if next_mode.certificate['status']=='BALANCED_SUPPLIED_CONTACT_CONE':
                stop='BALANCED_SUPPLIED_RIGID_CONE_ONLY';break
        except (ValueError,TimeoutError) as error:
            record.update(status='SEARCH_STOPPED_WITH_PRESERVED_FAILURE',error=type(error).__name__,reason=str(error))
            stop='DEADLINE' if isinstance(error,TimeoutError) else 'UNRESOLVED_SEARCH_GUARD';break
    return Discovery(q,cs,ids,tuple(states),dict(status='BOUNDED_ALGEBRAIC_INITIALIZATION_SEARCH_ONLY',
        termination=stop,steps=steps,original_seed_sha256=initial_hash,final_proposal_sha256=digest(q),
        all_original_identities=list(initial_ids),retained_identities=list(ids),
        last_supplied_rigid_force_residual_N=last_force,maximum_steps=maximum_steps,
        maximum_no_progress=maximum_no_progress,maximum_precursor_repeats=maximum_precursor_repeats,
        maximum_projection_attempts=maximum_projection_attempts,
        rejected_precursor_counts=repeats,accepted_material_seed=False,material_seed_committed=False,
        requires_full_material_initialization=True,requires_current_material_branch_rebuild=True,
        requires_complete_whole_volume_audit=True,continuous_path_certified=False,
        global_first_contact_certified=False,complete_contact_manifold=False,
        material_equilibrium=False,physical_strength=None))
