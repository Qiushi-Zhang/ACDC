"""Explicit development acceptance inventory; never projects unknowns to zero.

This is a conservative inventory of the current result schemas, not an
independent physical verifier. Unknown nested status schemas fail closed.
Criterion decisions and remaining sub-evidence are reported separately.
"""
from .loop import digest

ERROR_STATES={'EVALUATOR_ERROR','UNRESOLVED','UNKNOWN','PIPELINE_GAP','CAPABILITY_ERROR','EXECUTION_ERROR',
              'MODEL_OUTSIDE_REGIME','NOT_RUN','NOT_RUN_ASSEMBLY_FAILURE','INCOMPLETE','UNSUPPORTED'}


def inventory(raw,expected):
    if raw.get('status')=='REJECTED_INPUT':
        return dict(acceptance_complete=False,admission='REJECTED_INPUT',resolved_criteria=[],
                    unresolved_criteria=list(expected),unresolved_subchecks=[],criterion_score=None)
    rows=raw.get('benchmark_report',{}).get('criteria',[]);ids=[r.get('id') for r in rows]
    if len(ids)!=len(set(ids)) or set(ids)!=set(expected):raise ValueError('Exact seventeen-criterion coverage required')
    resolved=[];policy=[];measured=[]
    for row in rows:
        if row.get('decision_basis')=='BENCHMARK_POLICY':
            policy.append(row['id'])
            explanation=row.get('strength_report',{})
            if (row['id']=='HC-05' and row.get('policy_id')=='unevaluable-fem-zero-v1' and
                row.get('status')=='DECIDED' and row.get('verdict')=='NO' and row.get('points')==0 and
                row.get('physical_strength_verdict') is None and explanation.get('policy_id')==row['policy_id'] and
                explanation.get('reason') and explanation.get('failure_evidence') and
                explanation.get('stress_measurement') is None):resolved.append(row['id'])
        elif row.get('status')=='DECIDED' and row.get('verdict') in ('YES','NO') and row.get('evidence'):
            resolved.append(row['id']);measured.append(row['id'])
    unknown=[]
    def walk(value,path):
        if isinstance(value,list):
            for i,child in enumerate(value):walk(child,path+'/'+str(i))
        elif isinstance(value,dict):
            for k,v in value.items():
                p=path+'/'+k
                if ((k in ('status','category','fem_execution') and isinstance(v,str) and v in ERROR_STATES)
                    or (k in ('gaps','incomplete','unknowns','unresolved_subchecks') and bool(v))
                    or (k.startswith('unresolved') and bool(v))
                    or (k=='all_subchecks_resolved' and v is False)):
                    unknown.append(dict(path=p,value=v,evidence_sha256=digest(value)))
                walk(v,p)
    walk(raw.get('results',[]),'/results')
    walk(rows,'/criteria')
    checked=raw.get('checked_obligations');required=raw.get('expected_obligations')
    if not required or checked!=required:unknown.append(dict(path='/coverage',reason='Obligation coverage differs'))
    obligation_complete=bool(required) and checked==required and len(required)==len(set(required))
    execution_valid=not any(r.get('error') or r.get('status')=='EXECUTION_ERROR' for r in raw.get('results',[]))
    decisions_complete=(set(resolved)==set(expected) and raw.get('benchmark_report',{}).get('status')=='COMPLETE'
        and obligation_complete and execution_valid and raw.get('source_unchanged') is True)
    complete=decisions_complete and not unknown
    return dict(acceptance_complete=complete,admission='ACCEPTED_FOR_EVALUATION',resolved_criteria=sorted(resolved),
        criterion_decisions_complete=decisions_complete,obligation_coverage_complete=obligation_complete,execution_valid=execution_valid,
        exhaustive_subchecks_complete=not unknown,
        unresolved_criteria=sorted(set(expected)-set(resolved)),policy_only_criteria=sorted(policy),
        evidence_backed_criteria=sorted(measured),unmeasured_strength=('HC-05' in policy),
        unresolved_subchecks=unknown,criterion_score=raw.get('benchmark_report',{}).get('score'),
        qualification='Current-schema coverage inventory, not independent physical validation or a release acceptance certificate')
