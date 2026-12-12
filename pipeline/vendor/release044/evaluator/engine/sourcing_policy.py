"""Explicit source-only zero for completed bounded research, never a fake fact."""
from copy import deepcopy
POLICY='bounded-unverified-sourcing-zero-v1'

def apply(evidence,policy,entries):
    from supervisor.loop import digest
    from supervisor.catalog_evidence import validate_facts
    if policy.get('id')!=POLICY or policy.get('entries')!=entries:raise ValueError('Source batch policy/input binding changed')
    ids=[digest(e) for e in entries]
    attempts=policy.get('attempts',[]);proposals=policy.get('proposals',[])
    for rows in (attempts,proposals):
        if len(rows)!=len(ids) or {r['id'] for r in rows}!=set(ids):raise ValueError('Source batch is incomplete')
    if any(r['status'] not in ('RETRIEVED','RETRIEVAL_UNAVAILABLE') for r in attempts):raise ValueError('Source investigation not completed')
    covered={u for e in entries for u in e['unit_ids']}
    out=deepcopy(evidence);out['source_policy_zeros']=[]
    if out.get('input_errors'):return out
    for gap in out.get('gaps',[]):
        uid=gap.get('unit')
        if uid not in covered:raise ValueError('Unverified gap is outside completed source batch')
        out['source_policy_zeros'].append(dict(unit=uid,policy_id=POLICY,
            reason='FAIL—sourcing unverified after bounded evaluator investigation',original_gap=gap,
            claim='No claim that product is fake or unavailable; no source dimensions invented'))
    out['sourcing_investigation']=dict(policy_id=POLICY,batch_sha256=digest(policy),selection_count=len(entries))
    return out
