"""Explicit, hash-bound continuation after a user-authorized evaluator revision.

Preserves the previous terminal experiment. Re-evaluates exactly its submitted
D0, never repeats that designer stage or reuses its obsolete evaluation score.
"""
import copy
from pathlib import Path
from .config import read
from .files import tree, sha

def bind(previous_sequence, first_entry):
    root=Path(previous_sequence).resolve()
    plan=read(root/'plan.json');state=read(root/'status.json')
    if state['status']!='STOPPED_EVALUATOR_OR_INFRASTRUCTURE':
        raise ValueError('Continuation requires a preserved terminal failed sequence')
    old=plan['sequence']['experiments'][0]
    if old['id']!=first_entry['id']:raise ValueError('Continuation must retain first designer identity')
    a,b=copy.deepcopy(old['config']),copy.deepcopy(first_entry['config'])
    a.pop('release_sha256');b.pop('release_sha256')
    if a!=b:raise ValueError('Only the declared evaluator revision may change continuation configuration')
    status_path=root/'runs'/old['id']/'status.json';run=read(status_path)
    if len(run['records'])!=1 or run['records'][0]['design']!='D0' or run['records'][0]['status']!='EVALUATOR_ERROR':
        raise ValueError('Only the sole submitted, unscored D0 can seed this continuation')
    stage=run['stages']['D0'];record=run['records'][0]
    if stage['status']!='SUBMITTED':raise ValueError('D0 was not submitted')
    source=Path(record['submission']).resolve();report_path=Path(record['report']).resolve()
    if not source.is_relative_to(root) or not report_path.is_relative_to(root):raise ValueError('Previous evidence escaped its run')
    report=read(report_path);files=tree(source)
    if report['status']!='EVALUATOR_ERROR' or report['score'] is not None or files!=report['input_hashes']:
        raise ValueError('Previous submission or failed report binding changed')
    return dict(schema='authorized-unchanged-D0-reevaluation-v1',source=str(source),files=files,
                previous_sequence=str(root),evidence={str(p):sha(p) for p in [root/'plan.json',root/'status.json',status_path,report_path]},
                previous_release=report['release'],previous_designer_stage=stage,
                intervention='User-authorized evaluator correction; unchanged D0 re-evaluated; no claim of an uninterrupted original experiment')

def verify_seed(seed):
    if seed.get('schema')=='authorized-terminal-final-handoff-v1':
        from .final_handoff import verify_terminal
        return verify_terminal(seed)
    if seed.get('schema')=='authorized-regrade-submitted-designs-v3':
        for row in seed['submitted_designs']:
            if tree(row['source'])!=row['files']:raise ValueError('Continuation submission changed')
        if any(sha(p)!=h for p,h in seed['evidence'].items()):raise ValueError('Prior terminal evidence changed')
        return Path(seed['submitted_designs'][0]['source'])
    if seed.get('schema')=='authorized-unchanged-design-reevaluation-v2':
        for row in [seed,*seed['prior_rejections']]:
            if tree(row['source'])!=row['files']:raise ValueError('Continuation submission changed')
        if any(sha(p)!=h for p,h in seed['evidence'].items()):raise ValueError('Prior terminal evidence changed')
        return Path(seed['source'])
    if seed.get('schema')!='authorized-unchanged-D0-reevaluation-v1':raise ValueError('Unrecognized continuation binding')
    if tree(seed['source'])!=seed['files']:raise ValueError('Continuation submission changed')
    if any(sha(p)!=h for p,h in seed['evidence'].items()):raise ValueError('Prior terminal evidence changed')
    return Path(seed['source'])


def bind_experiment(previous, config, *, allow_evaluator_call_limit_increase=False, regrade_all_submitted=False):
    """Re-evaluate a terminal unscored design; carry only prior admission zeros.

    Earlier measured scores require separate new-release re-evaluation and are
    deliberately unsupported here. No designer stage is silently repeated.
    """
    from .submission_policy import can_continue
    root=Path(previous).resolve(); state=read(root/'status.json')
    old=read(root/'experiment.json');new=copy.deepcopy(config)
    old.pop('release_sha256');new.pop('release_sha256')
    resource_change=None
    if allow_evaluator_call_limit_increase:
        before=old.get('agent_harness',{}).get('max_agent_calls')
        after=new.get('agent_harness',{}).get('max_agent_calls')
        if type(before) is not int or type(after) is not int or not 1 <= before < after <= 64:
            raise ValueError('Authorized evaluator call limit must strictly increase within supported bounds')
        resource_change=dict(field='agent_harness.max_agent_calls',before=before,after=after)
        new['agent_harness']['max_agent_calls']=before
    if old!=new:raise ValueError('Only the evaluator revision may change continuation configuration')
    if state['status']!='STOPPED_EVALUATOR_EVALUATOR_ERROR' or not state.get('records'):
        raise ValueError('Continuation requires a terminal evaluator error')
    rows=state['records']; evidence={str(p):sha(p) for p in [root/'status.json',root/'experiment.json',root/'freeze.json']}
    bound=[]
    for i,row in enumerate(rows):
        if row['design']!='D'+str(i):raise ValueError('Noncontiguous previous design history')
        label=row['design'];stage=state['stages'][label]
        if stage['status']!='SUBMITTED':raise ValueError('Previous design not submitted')
        source=Path(row['submission']).resolve();report_path=Path(row['report']).resolve()
        if not source.is_relative_to(root) or not report_path.is_relative_to(root):raise ValueError('Previous evidence escaped its run')
        report=read(report_path);files=tree(source)
        if files!=report['input_hashes']:raise ValueError('Previous submission binding changed')
        if row['status']!=report['status'] or row['score']!=report['score']:raise ValueError('Previous record/report mismatch')
        if i==len(rows)-1:
            if report['status']!='EVALUATOR_ERROR' or report['score'] is not None:raise ValueError('Last design must be unscored evaluator error')
        elif regrade_all_submitted:
            if not can_continue(report):raise ValueError('Prior submitted design has no completed benchmark outcome')
        elif report['status']!='REJECTED_INPUT' or report['score']!=0 or not can_continue(report):
            raise ValueError('Earlier measured results require separate re-evaluation; only prior admission zeros can be carried')
        evidence[str(report_path)]=sha(report_path)
        bound.append(dict(design=label,source=str(source),files=files,report=str(report_path),previous_designer_stage=stage))
    last=bound[-1]
    if len(rows)>config['revisions']+1:raise ValueError('Continuation exceeds original design count')
    if regrade_all_submitted:
        return dict(schema='authorized-regrade-submitted-designs-v3',start_index=0,
            previous_run=str(root),submitted_designs=bound,evidence=evidence,
            authorized_resource_change=resource_change,
            intervention='User-authorized corrected restart: re-evaluate all unchanged submitted designs under one fixed evaluator, then generate only remaining designs; preserve historical outcomes')
    return dict(last,schema='authorized-unchanged-design-reevaluation-v2',start_index=len(rows)-1,
                authorized_resource_change=resource_change,
                previous_run=str(root),prior_rejections=bound[:-1],evidence=evidence,
                intervention='User-authorized versioned evaluator correction; unchanged failed design re-evaluated, no repeated designer stage; historical run remains stopped')
