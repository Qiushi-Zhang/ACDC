"""Same deterministic/source/affected-leaf sequence as release040's supervisor."""
import json
import time
import subprocess
import signal
from pathlib import Path
from .files import write, tree, digest
from .release import SOURCE, verify, imports
from .api import SelectedEvidenceTransport

def evaluate_via_runtime(source, output, config, runtime_config, ledger, keys, local_only=False):
    """Credential-free CAD subprocesses; evidence transport keys cross only a pipe.

    Keep the controller/designer scope in the user's systemd session. Only the
    evaluator process needs historical dependency paths mapped in a namespace.
    """
    from .runtime import command
    output=Path(output).resolve();ledger=Path(ledger).resolve()
    if output.exists():raise ValueError('Evaluation output already exists')
    output.parent.mkdir(parents=True,exist_ok=True);ledger.parent.mkdir(parents=True,exist_ok=True)
    control=dict(source=str(Path(source).resolve()),output=str(output),config=config,ledger=str(ledger),
                 keys=keys,local_only=local_only)
    process=None
    try:
        cmd=command(runtime_config,[output.parent,ledger.parent],['/usr/bin/python3','-m','mechascent.evaluation_child'])
        process=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                 start_new_session=True,text=True)
        stdout,stderr=process.communicate(json.dumps(control),timeout=config['evaluator']['seconds']+15)
        (output.parent/(output.name+'.launch.log')).write_text(stdout+stderr)
        if process.returncode:
            raise RuntimeError('Evaluator subprocess failed; inspect bound output/failure.json and launch log')
        return json.loads((output/'result.json').read_text())
    except BaseException as exc:
        if process is not None and process.poll() is None:os_kill_group(process)
        from .inspection import exception_issue,VERSION
        item=exception_issue('runtime_launcher',exc)
        receipt=output.parent/(output.name+'.inspection.json')
        if not receipt.exists():
            write(receipt,dict(protocol=VERSION,status='RUNTIME_HALT',agent_calls=0,
                issue=item,disposition=item.get('suppression') or 'RUNTIME_UNAVAILABLE',
                child_audit=str(output/'failure.json'),score=None))
        raise
    finally:
        control.pop('keys',None)

def os_kill_group(process):
    import os
    os.killpg(process.pid,signal.SIGKILL);process.wait()

def _evidence_roots(output):
    # Explicit credential-free CAD worker roots only. Never API/source cache,
    # control-pipe contents, environment, credentials, or arbitrary paths.
    return [output/name for name in ('A000','A001','A000_runtime','A001_runtime')]


def evaluate(source, output, config, api=None, keys=None, local_only=False):
    if config.get('evaluation_mode') == 'typed_programmatic':
        from .typed_evaluate import evaluate as typed_evaluate
        return typed_evaluate(source,output,config,api,keys,local_only)
    raise ValueError('Pipeline129 production requires typed_programmatic; legacy evaluators are archival only')
    if config.get('evaluation_mode') == 'agent_led':
        if local_only or api is None or keys is None:
            raise ValueError('Agent-led mode requires its selected agent; use harness tools for explicit offline tests')
        from .harness import evaluate as agent_led_evaluate
        return agent_led_evaluate(source, output, config, api, keys)
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.is_relative_to(source):
        raise ValueError('Evaluation output must be outside submission')
    output.mkdir(parents=True, exist_ok=False)
    started=time.monotonic();deadline=started+config['evaluator']['seconds']
    stage='freeze';binding=None;before=None;result={};information=None;acquisition=None
    skipped=[];worker_result=None
    def inspect(current,folder,seed=(),disabled=None):
        from .information import resolve
        from .cad_information import dispatch
        sequence=0
        transport=None
        if not local_only and api is not None and keys is not None and not disabled:
            transport=SelectedEvidenceTransport(config['evaluator'],api,keys).information
        def backend(selected,raw,gap):
            nonlocal sequence,worker_result
            target=folder/'tools'/str(sequence).zfill(3);sequence+=1
            response=dispatch(source,target,selected,raw,gap,deadline)
            if response.get('status')=='VALIDATED_AND_REEVALUATED':worker_result=target/'result.json'
            return response
        return resolve(current,source,folder,transport,backend,deadline,**config['information_limits'],
            evidence_roots=_evidence_roots(output),seed_issues=seed,
            disabled_reason=disabled or ('LOCAL_ONLY' if local_only else None))
    try:
        binding=verify()
        stage='input_binding';before=tree(source)
        stage='runtime_import';imports()
        from supervisor.mechanical_runtime import snapshot, worker
        from supervisor.mechanical_coverage import inventory
        from supervisor.catalog_pipeline import requests, acquire, needs_research
        from supervisor.source_retrieval import Collector
        from registry import CRITERIA
        stage='freeze'
        manifest=snapshot(SOURCE,output/'execution_snapshot',dict(experiment=config,local_only=local_only))
        if manifest['sha256']!=config['release_sha256']:
            raise ValueError('Execution source differs from experiment freeze')
        write(output/'launch.json',dict(release=binding,evaluator=config['evaluator'],input_hashes=before))
        stage='mechanical_worker'
        result=worker(output/'execution_snapshot',source,output/'A000',deadline)
        worker_result=output/'A000/result.json'
        stage='coverage';coverage=inventory(result,CRITERIA)
        if result.get('status')!='REJECTED_INPUT' and needs_research(result):
            stage='source_request';entries,skipped=requests(source)
            if entries:
                stage='transport_setup'
                if not local_only and (api is None or keys is None):
                    raise ValueError('Configured evaluator-agent transport required')
                provenance=dict(input=digest(result['input_hashes']),code=manifest['sha256'],
                    policy=digest(dict(scope='benchmark',source_scope='validated-source-facts-v1')),
                    runtime=digest(result['legacy_binding']))
                transport=SelectedEvidenceTransport(config['evaluator'],api,keys or {})
                stage='source_acquisition'
                acquisition=acquire(entries,Collector(output/'source_cache'),transport,output/'catalog',
                    config['evaluator']['model'],provenance,deadline,allow_agentic=not local_only,research_sources=True)
                if acquisition['products']:
                    stage='catalog_rerun'
                    result=worker(output/'execution_snapshot',source,output/'A001',deadline,output/'catalog',output/'A000/result.json')
                    stage='coverage';coverage=inventory(result,CRITERIA);worker_result=output/'A001/result.json'
        # All unresolved result families (including unknown categories and FEM
        # execution errors) now reach the common inspection inventory.
        stage='information'
        result,information=inspect(result,output/'information')
        stage='coverage';coverage=inventory(result,CRITERIA)
        stage='integrity'
        if tree(source)!=before or verify()!=binding:
            raise ValueError('Submission or frozen evaluator changed')
        from .inspection import inventory as issue_inventory
        unresolved_errors=[x for x in issue_inventory(result) if not x.get('suppression')]
        complete=coverage.get('criterion_decisions_complete') is True and not unresolved_errors
        report=dict(schema='mechascent-experiment-evaluation-v2',status='COMPLETE' if complete else result['status'],
            score=result.get('benchmark_report',{}).get('score') if complete else None,
            feasible=result.get('benchmark_report',{}).get('feasible') if complete else None,
            criteria=result.get('benchmark_report',{}).get('criteria',[]),coverage=coverage,
            release=binding,input_hashes=before,elapsed_seconds=time.monotonic()-started,
            evaluator=config['evaluator'],source_acquisition=acquisition,source_skips=skipped,
            information_resolution=information,
            paid_calls=(acquisition['agent_calls'] if acquisition else 0)+information['agent_calls'],
            worker_result=str(worker_result))
        if not complete and report['status']=='COMPLETE':report['status']='EVALUATOR_INCOMPLETE'
        from .submission_policy import apply as submission_outcome
        stage='submission_outcome';report=submission_outcome(report,result)
        stage='report_write';write(output/'result.json',report)
        return report
    except BaseException as exc:
        from .inspection import exception_issue,VERSION
        failure=exception_issue(stage,exc)
        # Never re-enter a failed inspector/transport or alter the original
        # exception/stop outcome. Diagnosis cannot convert an exception to zero.
        if stage!='information' and before is not None:
            try:
                disabled=failure.get('suppression')
                if tree(source)!=before or verify()!=binding:disabled='INTEGRITY_HALT'
                _,information=inspect(result,output/'failure_inspection',seed=[failure],disabled=disabled)
            except BaseException as inspection_error:
                information=dict(protocol=VERSION,status='INSPECTION_FAILED',
                    error_type=type(inspection_error).__name__,original_error_preserved=True,
                    audit=str(output/'failure_inspection/audit.json'))
        elif stage=='information':
            information=dict(protocol=VERSION,status='INSPECTION_HALTED',
                original_error_preserved=True,audit=str(output/'information/audit.json'))
        else:
            information=dict(protocol=VERSION,status=failure.get('suppression') or 'NO_BOUND_SUBMISSION',
                agent_calls=0,issue_records=[dict(issue=failure,disposition=failure.get('suppression') or 'NO_BOUND_SUBMISSION')])
        try:
            write(output/'failure.json',dict(status='EVALUATOR_ERROR',error_type=type(exc).__name__,stage=stage,
                score=None,physical_strength_verdict=None,elapsed_seconds=time.monotonic()-started,
                release=binding,information_resolution=information))
        except OSError:
            # Preserve the original failure even if the output became unwritable.
            pass
        raise
