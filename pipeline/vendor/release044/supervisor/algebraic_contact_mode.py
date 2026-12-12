"""Unaccepted algebraic mode proposals with explicitly inactive old features.

A positive old gap requires zero force but says nothing about whole-solid
separation. Closed rows still require the original finite-feature/normal-cone
validator. This class intentionally has NO accepted at() operation. Every
candidate must undergo full material initialization, current geometry and
volume checks before it can be an initialization for a material solver.
"""
import time
import numpy as np
from scipy.optimize import brentq
from .unilateral_path import BranchProposal
from .contact_release import classify_rows


class RejectedModeRoot(ValueError):
    """Preserved, explicitly unaccepted root for feature-boundary diagnosis."""
    def __init__(self,reason,state,diagnostic):
        super().__init__(reason)
        self.state=np.array(state,float,copy=True)
        self.state.flags.writeable=False
        self.diagnostic=diagnostic


class AlgebraicContactMode(BranchProposal):
    def contact_matrix(self,q,*,trial):
        if not trial:
            classify_rows(self.contacts,q,(),gap_tolerance_mm=self.tolerance)
        return super().contact_matrix(q,trial=True)

    def validate(self,q):
        B,g=self.original(q);C,cg=self.contact_matrix(q,trial=True)
        if np.max(abs(g),initial=0)>self.tolerance or np.max(abs(cg[self.kept]),initial=0)>self.tolerance or np.min(cg,initial=0)<-self.tolerance:
            raise ValueError('Original equations or known signed inequalities failed')
        classification=classify_rows(self.contacts,q,self.kept,gap_tolerance_mm=self.tolerance)
        return dict(status='ALGEBRAIC_MODE_CLASSIFICATION_ONLY',original_bilateral_rows=len(B),
            known_contact_rows=len(cg),kept_contact_rows=self.kept.tolist(),
            maximum_bilateral_gap_mm=float(np.max(abs(g),initial=0)),
            maximum_kept_gap_mm=float(np.max(abs(cg[self.kept]),initial=0)),
            minimum_known_gap_mm=float(np.min(cg,initial=0)),classification=classification,
            all_known_final_geometry_checked=False,whole_volume_separation_required=True,
            accepted_initialization=False,continuous_path_certified=False,
            material_equilibrium=False,physical_strength=None)

    def at(self,length):
        raise ValueError('Algebraic contact modes have no accepted at(); independent material and volume validation required')


def envelope_mode(branch,candidates,length,*,root_tolerance=1e-12,max_evaluations=100):
    """First root of the SUPPLIED gap envelope, still an unaccepted candidate.

    No claim that unbracketed features or other bodies cannot collide earlier.
    Invalid first physical feature/cone roots reject instead of being skipped.
    """
    if type(branch) is not AlgebraicContactMode or not candidates or not np.isfinite([length,root_tolerance]).all() or min(length,root_tolerance)<=0 or not isinstance(max_evaluations,int) or max_evaluations<3:
        raise ValueError('Explicit bounded algebraic mode and envelope required')
    cache={}
    def values(s):
        if time.monotonic()>=branch.deadline:raise TimeoutError('Algebraic contact envelope deadline')
        if s not in cache:
            if len(cache)>=max_evaluations:raise ValueError('Algebraic envelope evaluation cap')
            q=branch.algebraic_at(s);v=[]
            for c in candidates:
                if time.monotonic()>=branch.deadline:raise TimeoutError('Algebraic contact envelope deadline')
                a=np.asarray(c.evaluate(q,trial=True)['values_mm'])
                if a.shape!=(1,) or not np.isfinite(a).all():raise ValueError('One finite candidate gap required')
                v.append(float(a[0]))
            cache[s]=(q,np.array(v))
        return cache[s]
    if np.min(values(0.)[1])<=0 or np.min(values(length)[1])>=0:
        raise ValueError('Positive starting envelope and negative endpoint required')
    root=brentq(lambda s:float(np.min(values(s)[1])),0.,length,xtol=root_tolerance,rtol=1e-13,maxiter=max_evaluations)
    q,g=values(root);selected=np.flatnonzero(abs(g)<=branch.tolerance)
    if not len(selected) or np.min(g)<-branch.tolerance:raise ValueError('Closed candidate envelope required')
    known=None;known_error=None;known_failures=[];candidate_checks=[]
    try:known=branch.validate(q)
    except ValueError as e:
        known_error=str(e)
        # Diagnostics never substitute for the original whole-branch gate.
        # Replay each literal row to retain its original identity and failure.
        for i,c in enumerate(branch.contacts):
            if time.monotonic()>=branch.deadline:raise TimeoutError('Rejected-root diagnostic deadline')
            try:classify_rows([c],q,[0] if i in branch.kept else [],gap_tolerance_mm=branch.tolerance)
            except ValueError as row_error:known_failures.append(dict(index=i,reason=str(row_error)))
    for i in selected:
        if time.monotonic()>=branch.deadline:raise TimeoutError('Final-root feature diagnostic deadline')
        try:
            r=candidates[i].evaluate(q)
            if abs(float(r['values_mm'][0]))>branch.tolerance or r.get('algebraic_trial_only') or not r.get('source_cone_verified'):
                raise ValueError('Final event candidate lacks original source normal proof')
            if not(r.get('finite_patch_verified') or (r.get('both_finite_edges_verified') and r.get('target_cone_verified'))):
                raise ValueError('Final event candidate lacks finite feature proof')
            candidate_checks.append(dict(index=int(i),physical_feature_valid=True))
        except ValueError as e:candidate_checks.append(dict(index=int(i),physical_feature_valid=False,reason=str(e)))
    failures=[r for r in candidate_checks if not r['physical_feature_valid']]
    if known_error is not None or failures:
        raise RejectedModeRoot(known_error or failures[0]['reason'],q,dict(
            status='REJECTED_SUPPLIED_ENVELOPE_ROOT',chord_parameter=float(root),
            selected_indices=selected.tolist(),candidate_gaps_mm=g.tolist(),projection_evaluations=len(cache),
            known_branch_valid=known_error is None,known_branch_error=known_error,known_row_failures=known_failures,
            selected_candidate_checks=candidate_checks,accepted_initialization=False,
            global_first_contact_certified=False,continuous_path_certified=False,material_equilibrium=False,physical_strength=None))
    return q.copy(),dict(status='UNACCEPTED_ALGEBRAIC_CONTACT_MODE_EVENT',chord_parameter=float(root),
        selected_indices=selected.tolist(),projection_evaluations=len(cache),known_row_classification=known,
        candidate_gaps_mm=g.tolist(),all_selected_features_checked=True,
        global_first_contact_certified=False,whole_volume_nonpenetration_certified=False,
        accepted_initialization=False,continuous_path_certified=False,material_equilibrium=False,physical_strength=None)
