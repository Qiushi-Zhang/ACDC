"""Bounded supplied-root inventory, NEVER an accepted contact event or path.

An invalid directed supporting-plane crossing can be a mesh sampling artifact
on an already contacting physical face. Preserve every failed root instead of
loosening its normal cone. Later physically classifiable roots are additional
INITIALIZATION PROPOSALS only. This inventory proves neither that they are the
first physical event nor that any intervening trajectory is collision-free.
The stricter envelope API continues to reject its first invalid root.
"""
import time
import numpy as np
from .algebraic_contact_mode import AlgebraicContactMode,envelope_mode,RejectedModeRoot


def catalog_roots(branch,candidates,length,*,maximum_roots=128,max_evaluations_per_root=32):
    if type(branch) is not AlgebraicContactMode or not isinstance(maximum_roots,int) or not 1<=maximum_roots<=128:
        raise ValueError('Bounded explicit algebraic mode root inventory required')
    if not candidates or len(candidates)>maximum_roots or not isinstance(max_evaluations_per_root,int) or not 3<=max_evaluations_per_root<=100:
        raise ValueError('Candidate and projection budgets required before root dispatch')
    if not np.isfinite(length) or length<=0:raise ValueError('Positive finite diagnostic chord required')
    rows=[];states=[]
    for index,c in enumerate(candidates):
        if time.monotonic()>=branch.deadline:raise TimeoutError('Root inventory deadline')
        try:
            q,r=envelope_mode(branch,[c],length,max_evaluations=max_evaluations_per_root)
            feature=True
        except RejectedModeRoot as e:q=e.state;r=e.diagnostic;feature=False
        # Any unbracketed, algebraically infeasible or timed-out root aborts
        # the inventory; it is not silently omitted from coverage.
        states.append(np.array(q,copy=True))
        rows.append(dict(index=index,chord_parameter=r['chord_parameter'],
            supplied_root_physically_classifiable=feature,diagnostic=r,
            accepted_initialization=False,global_first_contact_certified=False,
            intervening_path_certified=False,material_equilibrium=False,physical_strength=None))
    return states,dict(status='SUPPLIED_ROOT_INVENTORY_ONLY',rows=rows,
        all_supplied_brackets_retained=True,all_feature_families_covered=False,
        accepted_initialization=False,global_first_contact_certified=False,
        intervening_path_certified=False,material_equilibrium=False,physical_strength=None)
