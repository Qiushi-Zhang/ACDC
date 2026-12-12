"""Credential-free native execution of only confirmed unresolved producers.

Called in the pinned FreeCAD runtime by runner.py. It never edits or reseeds an
old engine_state. Reused prerequisites retain their original result hashes.
"""
import copy
import json
import sys
import time
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from protocol_v5 import ProtocolError


class IntegrityFailure(ProtocolError):
    """Keep serialized protected faults protected across the native boundary."""


def clean_result(row):
    from protocol_v5 import _clean
    try:_clean(row)
    except ProtocolError as exc:
        if str(exc).startswith('Protected outcome at '):
            raise IntegrityFailure('INTEGRITY_HALT '+str(exc)) from exc
        raise


def normalize_native_result(row):
    """Use the ordinary native JSON boundary before strict protocol checks.

    No custom encoder, scalar coercion, NaN allowance, or row repair is used.
    Precheck keys and protected markers so JSON key coercion or a later scalar
    serialization error cannot conceal a protected outcome.
    """
    active=set()
    def guard(value, pointer='$'):
        if not isinstance(value,(dict,list,tuple)):
            return
        identity=id(value)
        if identity in active:
            raise ProtocolError('Circular native JSON container at '+pointer)
        active.add(identity)
        try:
            if isinstance(value,dict):
                if not all(isinstance(key,str) for key in value):
                    raise ProtocolError('Non-string key at '+pointer)
                markers={key:str(value[key]) for key in ('status','error_type','type','error','reason')
                         if isinstance(value.get(key),str)}
                clean_result(markers)
                for key,child in value.items():guard(child,pointer+'/'+key)
            else:
                for index,child in enumerate(value):guard(child,pointer+'/'+str(index))
        finally:
            active.remove(identity)
    guard(row)
    try:
        normalized=json.loads(json.dumps(row,allow_nan=False))
    except (TypeError,ValueError,OverflowError) as exc:
        raise ProtocolError('Native result is not finite JSON: '+str(exc)) from exc
    clean_result(normalized)
    return normalized


def validate_reuse(plan, manifest, receipt, check_artifact):
    from protocol_v5 import digest, ProtocolError
    expected = dict(plan_sha256=plan['plan_sha256'],
                    old_binding=plan['old_binding'], new_binding=plan['new_binding'],
                    compiled_sha256=manifest['compiled_sha256'],
                    selected_jobs=manifest['selected_jobs'], reused_jobs=manifest['reused_jobs'],
                    prior_engineering_sha256=manifest['prior_engineering_sha256'],
                    retained_criterion_sha256={k:plan['prior_criterion_sha256'][k] for k in plan['retained_criteria']})
    if receipt.get('schema') != 'selective-prerequisite-review172-v1':
        raise ProtocolError('Missing independently reviewed prerequisite compatibility')
    if any(receipt.get(k) != v for k,v in expected.items()):
        raise ProtocolError('Prerequisite compatibility binding differs')
    if receipt.get('personal_dependency_review_complete') is not True or receipt.get('invalidated_reused_jobs') != [] or receipt.get('invalidated_retained_criteria') != []:
        raise ProtocolError('Reuse not established; do not silently widen reevaluation')
    if not isinstance(receipt.get('reason'),str) or not receipt['reason'].strip():
        raise ProtocolError('Missing compatibility reasoning')
    evidence=receipt.get('evidence_hashes')
    if not isinstance(evidence,dict) or not evidence:
        raise ProtocolError('Missing compatibility evidence')
    for path,expected_sha in evidence.items():
        if check_artifact(path,expected_sha) is not True:
            raise ProtocolError("Compatibility evidence verification failed")
    return digest(receipt)


def execute_selected(compiled, previous, selected_ids, execute, order, integrity, checkpoint):
    """Small injectable dispatch seam; tests use inert protocol records, no CAD."""
    from protocol_v5 import ProtocolError
    jobs=compiled['jobs']; ids=[j['id'] for j in jobs]
    if len(ids)!=len(set(ids)) or len(selected_ids)!=len(set(selected_ids)) or not set(selected_ids)<=set(ids) or not selected_ids:
        raise ProtocolError('Invalid selected job population')
    ordered=list(order(compiled))
    if sorted(j['id'] for j in ordered)!=sorted(ids):
        raise ProtocolError('Execution plan changed population')
    results=copy.deepcopy(previous); executed=[]
    for identity in selected_ids:
        results.pop(identity,None)
    # Prior selected results cannot act as prerequisites for the current attempt.
    for job in ordered:
        if job['id'] not in selected_ids:
            continue
        integrity()
        row=normalize_native_result(execute(job,results))
        if row.get('id')!=job['id'] or row.get('method')!=job['method']:
            raise ProtocolError('Selected execution returned another job')
        results[job['id']]=copy.deepcopy(row);executed.append(job['id'])
        integrity();checkpoint(results,executed)
    if len(executed)!=len(set(selected_ids)):
        raise ProtocolError('Duplicate or omitted selected execution')
    for identity,row in previous.items():
        if identity not in selected_ids and results[identity]!=row:
            raise ProtocolError('Resolved prerequisite changed')
    return results,executed


def run(control):
    sys.path.insert(0,control['source_package'])
    from mechascent.files import tree,digest,sha,write
    from mechascent.config import read
    from mechascent.release import imports,verify
    from mechascent.attempt_outcomes import IntegrityFailure
    from protocol_v5 import select_jobs,validate_plan,preserve_job_origins
    imports()
    import bootstrap
    bootstrap.activate()
    from compiler import compile_submission
    from mechascent.harness_engine import context,execute_one
    from mechascent.capability_dependencies import can_attempt,blockers,blocked_row
    from mechascent.design_restrictions import check as check_design
    from execution import execution_plan
    from benchmark_score import criterion_rows
    source=Path(control['submission']);root=Path(control['output']);root.mkdir(exist_ok=False)
    plan=control['selective_plan'];bound=plan['new_binding'];prior=read(control['prior_engineering'])
    def artifact(path,expected):
        if sha(path)!=expected:raise IntegrityFailure('INTEGRITY_HALT selective artifact changed: '+str(path))
        return True
    def integrity():
        if tree(source)!=bound['input_hashes'] or verify()!=bound['release'] or digest(tree(control['source_package']))!=bound['package_sha256']:
            raise IntegrityFailure('INTEGRITY_HALT selective source/input binding')
        for path,expected in control['artifact_hashes'].items():artifact(path,expected)
    integrity()
    def verified(path,expected):artifact(path,expected);return True
    validate_plan(plan,read(control['prior_report']),read(Path(control['source_package'])/'designer_packet/criteria.json'),verified)
    rejection=check_design(source)
    if rejection:raise IntegrityFailure('INTEGRITY_HALT unchanged submission admission differs')
    compiled=compile_submission(source,'benchmark')
    if not can_attempt(compiled) or compiled['jobs']!=read(control['prior_compiled'])['jobs']:
        raise IntegrityFailure('INTEGRITY_HALT original/new compiled obligations differ')
    manifest=select_jobs(plan,compiled['jobs'],prior)
    reuse_sha=validate_reuse(plan,manifest,read(control['compatibility']),artifact)
    previous={r['id']:r for r in prior['results']}
    for identity in manifest['selected_jobs']:previous.pop(identity,None)
    (root/'engineering').mkdir()
    ctx,rejected=context(source,root/'engineering',compiled,previous)
    if rejected:raise IntegrityFailure('INTEGRITY_HALT unchanged native admission differs')
    # Do not certify old version policy rows under the new current-worker guard.
    ctx.pop('_current_fem_zero_receipt',None)
    ctx['selective_reuse_provenance']=dict(manifest=manifest,compatibility_sha256=reuse_sha)
    def execute(job,results):
        ctx['job_results']=copy.deepcopy(results)
        gaps=blockers(compiled,job)
        current=blocked_row(job,gaps) if gaps else execute_one(ctx,job)
        if job['method']=='assembly_translation':
            from protocol_v5 import retain_decided_assembly_operations
            from assembly_outcome import summarize
            original=next(r for r in prior['results'] if r['id']==job['id'])
            # Keep the entire actual new producer output before retaining valid
            # old per-operation evidence; never rewrite the original files.
            write(root/'assembly_fresh_producer.json',current)
            operations,retention=retain_decided_assembly_operations(original,current)
            answer=summarize([r['operation'] for r in operations],operations)
            current=copy.deepcopy(current);current['evidence']=answer
            current['status']='DECIDED' if answer['category']=='ENGINEERING' else 'EVALUATOR_ERROR'
            current['verdict']=answer['verdict']
            current['reason']=None if answer['category']=='ENGINEERING' else 'Selected assembly remains unresolved; retained decided operations preserve their original evidence'
            retention.update(prior_job_origin=prior.get('selective_provenance',{}).get('job_origins',{}).get(job['id'],plan['old_binding']),current_job_origin=bound)
            write(root/'assembly_operation_retention.json',retention)
        return current
    def checkpoint(results,executed):
        write(root/'checkpoint.json',dict(schema='selective172-checkpoint',results=results,executed_jobs=executed,
            plan_sha256=plan['plan_sha256'],manifest=manifest,reused_job_origins=plan['old_binding'],current_job_origin=bound))
    results,executed=execute_selected(compiled,{r['id']:r for r in prior['results']},manifest['selected_jobs'],execute,execution_plan,integrity,checkpoint)
    ctx['job_results']=results
    raw=dict(status='EVALUATOR_ERROR',scope='benchmark',results=[results[j['id']] for j in compiled['jobs']],
        expected_obligations=[j['id'] for j in compiled['jobs']],checked_obligations=[j['id'] for j in compiled['jobs']],
        executed_jobs=executed,reused_jobs=manifest['reused_jobs'],
        selective_provenance=dict(plan=plan,job_manifest=manifest,compatibility_sha256=reuse_sha,
            job_origins=preserve_job_origins(prior,[j['id'] for j in compiled['jobs']],executed,plan['old_binding'],bound)))
    selected=criterion_rows(raw,ctx,plan['selected_criteria'])
    if {r['id'] for r in selected}!=set(plan['selected_criteria']):
        raise IntegrityFailure('INTEGRITY_HALT selected criterion population')
    integrity()
    result=dict(selected_criteria=selected,engineering=raw,manifest=manifest,compatibility_sha256=reuse_sha)
    write(root/'response.json',result)
    return result


if __name__=='__main__':
    control=json.loads(Path(sys.argv[1]).read_text())
    try:run(control)
    except BaseException as exc:
        # Persist explicit type; parent must never downgrade protected failures.
        kind='IntegrityFailure' if isinstance(exc,ProtocolError) and str(exc).startswith('Protected outcome at ') else type(exc).__name__
        Path(control['failure_path']).write_text(json.dumps(dict(error_type=kind,reason=str(exc)))+'\n')
        raise
