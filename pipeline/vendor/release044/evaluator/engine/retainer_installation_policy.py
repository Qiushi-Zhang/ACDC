"""Explicit benchmark rejection of uncertified supported retainer paths.

Only completed radial-offset searches are covered. This is not proof that no
physical installation exists. Unsupported models and execution errors stay errors.
"""
import copy
POLICY_ID='uncertified-retainer-installation-zero-v1'
EXHAUSTED='No certified path in the radial-offset family; alternatives were not proved impossible'

def has_error(value):
    if isinstance(value,dict):
        if value.get('category') in ('EXECUTION_ERROR','SUBMISSION_ERROR') or value.get('error') or value.get('error_type'):return True
        return any(has_error(v) for v in value.values())
    return isinstance(value,list) and any(has_error(v) for v in value)

def apply(result,op,contacts,shapes=None):
    evidence=result.get('evidence',{});c=contacts.get(evidence.get('connection'),{})
    attempts=evidence.get('attempts')
    if shapes is not None and c.get('mechanism')=='split_ring_groove':
        from reversible_installation import ring_connection,Unsupported
        try:c=ring_connection(shapes,c)
        except Unsupported:return result
    if not (result.get('category')=='PIPELINE_GAP' and result.get('verdict') is None
            and result.get('predicate')=='reversible_installation'
            and evidence.get('reason')==EXHAUSTED and isinstance(attempts,list) and attempts
            and c.get('mechanism')=='split_ring_groove'
            and c['id'] in op.get('establishes_connections',[]) and op.get('instances')==[c['a']]
            and not has_error(result)):
        return result
    # Never mutate the original numerical evidence, which remains embedded intact.
    return dict(category='ENGINEERING',verdict='NO',predicate='reversible_installation',evidence=dict(
        policy_id=POLICY_ID,decision_basis='BENCHMARK_POLICY',physical_installability_verdict=None,
        connection=c['id'],ring=c['a'],owner=c['b'],operation=op['id'],
        reason='Required retaining-clip installation has no accepted certificate in the supported nominal model.',
        original_result=copy.deepcopy(result),
        corrective_action='Replace or redesign this retention arrangement and its installation sequence using a certifiable mechanism. Final placement alone is not accepted.',
        scope='Zero for affected assembly/fit criteria; mandatory feasibility fails. Does not ban certified groove retainers, assume physical impossibility, or waive installed retention/support checks.'))

def decisions(job):
    return [r['evidence'] for r in job.get('evidence',{}).get('operations',[])
            if r.get('verdict')=='NO' and r.get('evidence',{}).get('policy_id')==POLICY_ID]
