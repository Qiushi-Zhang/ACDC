"""First-order unilateral branch proposal with bounded nonlinear projection.

Contact equalities are selected from a verified nonpenetrating work direction,
not from the fact that a gap happens to be zero. Opening contacts remain in all
final inequality/geometry checks. Original bilateral equations are never
removed. This supplies geometry initialization only: no dynamics, finite-time
collision guarantee, stable equilibrium or material-strength certificate.
"""
import time
import numpy as np
from scipy.optimize import brentq
from .contact_force_cone import certify
from .kinematic_continuation import step


class BranchProposal:
    def __init__(self,bilateral,contacts,q,free,drive,deadline,*,gap_tolerance_mm=1e-9):
        self.bilateral=bilateral;self.contacts=tuple(contacts);self.q=np.array(q,float,copy=True);self.free=np.asarray(free,int);self.deadline=deadline;self.tolerance=gap_tolerance_mm
        if self.q.ndim!=1 or not np.isfinite(self.q).all() or self.free.ndim!=1 or len(set(self.free))!=len(self.free) or np.any(self.free<0) or np.any(self.free>=len(self.q)):
            raise ValueError('Finite state and original free coordinates required')
        B,bg=bilateral(self.q);self.bilateral_shape=B.shape
        if B.shape[1]!=len(self.q) or np.asarray(bg).shape!=(len(B),) or np.max(abs(bg),initial=0)>gap_tolerance_mm:
            raise ValueError('Original bilateral state is not closed')
        C,g=self.contact_matrix(self.q,trial=False);f=np.asarray(drive(self.q),float)
        if f.shape!=self.q.shape:raise ValueError('Whole original load required')
        self.certificate=certify(B[:,self.free],C[:,self.free],g,f[self.free],deadline,gap_tolerance_mm=gap_tolerance_mm)
        self.kept=np.zeros(0,int);self.opening=np.zeros(0,int);self.direction=np.zeros_like(self.q);self.cache={0.:(self.q.copy(),{})};self.algebraic_cache={0.:(self.q.copy(),{})}
        if self.certificate['status']=='BALANCED_SUPPLIED_CONTACT_CONE':return
        self.direction[self.free]=self.certificate['separating_direction']
        proof=self.certificate['first_order_work_certificate'];self.kept=np.asarray(proof['tangent_closed_rows'],int);self.opening=np.asarray(proof['opening_closed_rows'],int)
        self.validate(self.q)

    def contact_matrix(self,q,*,trial):
        C=[];g=[]
        for c in self.contacts:
            r=c.evaluate(q,trial=trial);cols=np.asarray(r['columns']);J=np.asarray(r['jacobian']);values=np.asarray(r['values_mm'])
            if (cols.ndim!=1 or cols.dtype.kind not in 'iu' or len(set(cols))!=len(cols) or np.any(cols<0) or np.any(cols>=len(self.q)) or J.shape!=(1,len(cols)) or values.shape!=(1,) or not np.isfinite(np.r_[J.ravel(),values]).all()):raise ValueError('One complete finite contact row required')
            row=np.zeros(len(self.q));row[cols]=J[0];C.append(row);g.append(values[0])
        return np.array(C).reshape(-1,len(self.q)),np.array(g)

    def original(self,q):
        B,g=self.bilateral(q)
        if B.shape!=self.bilateral_shape or np.asarray(g).shape!=(len(B),) or not np.isfinite(np.r_[B.ravel(),g]).all():raise ValueError('Original bilateral row set changed')
        return B,g

    def matrix(self,q):
        B,g=self.original(q);C,cg=self.contact_matrix(q,trial=True)
        return np.vstack((B,C[self.kept])),np.r_[g,cg[self.kept]]

    def validate(self,q):
        B,g=self.original(q);C,cg=self.contact_matrix(q,trial=False)
        if np.max(abs(g),initial=0)>self.tolerance or np.max(abs(cg[self.kept]),initial=0)>self.tolerance or np.min(cg,initial=0)<-self.tolerance:
            raise ValueError('Original equations or complete known contact inequalities failed')
        return dict(original_bilateral_rows=len(B),known_contact_rows=len(cg),kept_contact_rows=self.kept.tolist(),opening_contact_rows=self.opening.tolist(),max_bilateral_gap_mm=float(np.max(abs(g),initial=0)),max_kept_gap_mm=float(np.max(abs(cg[self.kept]),initial=0)),minimum_known_gap_mm=float(np.min(cg,initial=0)),all_known_final_geometry_checked=True,continuous_path_certified=False)

    def at(self,length):
        if time.monotonic()>=self.deadline:raise TimeoutError('Unilateral branch deadline')
        if not np.isfinite(length) or length<0:raise ValueError('Nonnegative finite chord parameter required')
        if self.certificate['status']=='BALANCED_SUPPLIED_CONTACT_CONE' and length>0:raise ValueError('No separating-work direction for supplied balanced cone')
        if length not in self.cache:
            self.cache[length]=step(self.matrix,self.validate,self.q,self.free,self.direction,length,self.deadline,gap_tolerance=min(1e-10,self.tolerance))
        return self.cache[length][0].copy()

    def algebraic_at(self,length):
        """Projected root-search trial; physical branch membership NOT certified.

        Preserves every original equation and known signed inequality. It may
        leave a finite patch or normal cone so that its first boundary can be
        bracketed. No returned trial may be accepted without validate().
        """
        if time.monotonic()>=self.deadline:raise TimeoutError('Unilateral branch deadline')
        if not np.isfinite(length) or length<0:raise ValueError('Nonnegative finite chord parameter required')
        if self.certificate['status']=='BALANCED_SUPPLIED_CONTACT_CONE' and length>0:raise ValueError('No separating-work direction for supplied balanced cone')
        def algebraic_gate(q):
            B,g=self.original(q);C,cg=self.contact_matrix(q,trial=True)
            if np.max(abs(g),initial=0)>self.tolerance or np.max(abs(cg[self.kept]),initial=0)>self.tolerance or np.min(cg,initial=0)<-self.tolerance:raise ValueError('Algebraic original equations or known inequalities failed')
            return dict(algebraic_trial_only=True,physical_geometry_certified=False)
        if length not in self.algebraic_cache:
            self.algebraic_cache[length]=step(self.matrix,algebraic_gate,self.q,self.free,self.direction,length,self.deadline,gap_tolerance=min(1e-10,self.tolerance))
        return self.algebraic_cache[length][0].copy()


def earliest_event(branch,candidates,length,*,root_tolerance=1e-12,tie_tolerance=1e-8,algebraic_precursor=False,algebraic_branch=False):
    """First zero within the supplied smooth candidate root brackets ONLY.

    Candidate rows must have positive gap at the starting state and negative
    gap at the endpoint. The caller independently supplies whole-surface event
    candidates. Explicit algebraic precursors may lack a pre-contact normal
    cone; EVERY final root still requires the unchanged physical validator.
    This function does NOT prove no intervening feature/other-body
    collision or identify unbracketed/nonmonotone roots.
    """
    if type(branch) is not BranchProposal or not candidates or not length>0 or min(root_tolerance,tie_tolerance)<=0:
        raise ValueError('Bounded branch and explicit smooth event candidates required')
    state=branch.algebraic_at if algebraic_branch else branch.at
    a=state(0.);b=state(length);roots=[]
    for i,c in enumerate(candidates):
        g0=float(c.evaluate(a,trial=True)['values_mm'][0] if algebraic_precursor else c.evaluate(a)['values_mm'][0]);g1=float(c.evaluate(b,trial=True)['values_mm'][0])
        if not g0>0 or not g1<0:raise ValueError('Smooth event does not bracket a sign change')
        fn=lambda s:float(c.evaluate(state(s),trial=True)['values_mm'][0])
        r=brentq(fn,0.,length,xtol=root_tolerance,rtol=1e-13);final=c.evaluate(state(r))
        if abs(final['values_mm'][0])>branch.tolerance:raise ValueError('Final candidate contact not closed')
        roots.append((r,i))
    first=min(r for r,_ in roots);selected=[i for r,i in roots if abs(r-first)<=tie_tolerance]
    q=state(first)
    if any(abs(candidates[i].evaluate(q)['values_mm'][0])>branch.tolerance for i in selected):raise ValueError('Tied root candidates are not simultaneously closed')
    return q,dict(chord_parameter=first,selected_indices=selected,candidate_roots=roots,known_branch_validation=branch.validate(q),global_first_contact_certified=False,continuous_path_certified=False,algebraic_precursor_only=bool(algebraic_precursor),algebraic_projection_trials=bool(algebraic_branch),final_known_geometry_checked=True)


def envelope_event(branch,candidates,length,*,root_tolerance=1e-12,max_evaluations=100):
    """One bounded common projection search for supplied algebraic forecasts.

    Root of the minimum signed-gap envelope, with all original branch and tied
    candidate physical validators at the result. An invalid first envelope
    root rejects; it is never skipped. No global earliest-event or monotonicity
    certificate is inferred from finitely sampled signs.
    """
    if type(branch) is not BranchProposal or not candidates or not np.isfinite([length,root_tolerance]).all() or min(length,root_tolerance)<=0 or not isinstance(max_evaluations,int) or max_evaluations<3:raise ValueError('Bounded branch and candidate envelope required')
    cache={};evaluations=0
    def values(s):
        nonlocal evaluations
        if s not in cache:
            if evaluations>=max_evaluations:raise ValueError('Envelope evaluation cap')
            if time.monotonic()>=branch.deadline:raise TimeoutError('Envelope deadline')
            q=branch.algebraic_at(s);v=[]
            for c in candidates:
                if time.monotonic()>=branch.deadline:raise TimeoutError('Envelope deadline')
                r=np.asarray(c.evaluate(q,trial=True)['values_mm'])
                if r.shape!=(1,) or not np.isfinite(r).all():raise ValueError('One finite candidate gap required')
                v.append(float(r[0]))
            evaluations+=1;cache[s]=(q,np.array(v))
        return cache[s]
    a=values(0.)[1];b=values(length)[1]
    if np.min(a)<=0 or np.min(b)>=0:raise ValueError('Positive starting envelope and negative endpoint required')
    first=brentq(lambda s:float(np.min(values(s)[1])),0.,length,xtol=root_tolerance,rtol=1e-13,maxiter=max_evaluations)
    q,g=values(first);selected=np.flatnonzero(abs(g)<=branch.tolerance)
    if not len(selected) or np.min(g)<-branch.tolerance:raise ValueError('Envelope root has no closed admissible candidate')
    branch_result=branch.validate(q)
    for i in selected:
        r=candidates[i].evaluate(q)
        if abs(r['values_mm'][0])>branch.tolerance:raise ValueError('Final envelope contact not closed')
    return q.copy(),dict(chord_parameter=float(first),selected_indices=selected.tolist(),known_branch_validation=branch_result,candidate_gaps_mm=g.tolist(),projection_evaluations=evaluations,algebraic_projection_trials=True,final_known_geometry_checked=True,all_selected_final_geometry_checked=True,global_first_contact_certified=False,continuous_path_certified=False)
