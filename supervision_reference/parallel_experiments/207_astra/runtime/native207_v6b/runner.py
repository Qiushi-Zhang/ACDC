"""Separately bound unresolved AS-01 contract adjudication following selective mass repair.
Never a designer attempt or feedback release.

Plans are prepared only after actual diagnosis, repair validation and explicit
prerequisite compatibility review. --check never launches or loads credentials.
No existing full evaluator/cache is patched. One shared lease precedes its clock.
"""
import argparse
import copy
import datetime
import fcntl
import importlib.util
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE=Path(__file__).resolve().parent
A=HERE.parents[1]
W=A.parents[1]
N=W/'adaptive_hillclimb_206'
sys.path.append(str(N/'selective_172'))
sys.path.append(str(A/'runtime'))
T=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125/adaptive_hillclimb_206'


def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()


def before_import_guards(p):
    import hashlib
    from protocol_v6 import ProtocolError,digest
    package=Path(p['source_package'])
    observed={str(x.relative_to(package)):hashlib.sha256(x.read_bytes()).hexdigest() for x in sorted(package.rglob('*')) if x.is_file()}
    if digest(observed)!=p['selective_plan']['new_binding']['package_sha256']:
        raise ProtocolError('INTEGRITY_HALT source changed before imports')
    for path,expected in p['artifact_hashes'].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:
            raise ProtocolError('INTEGRITY_HALT external artifact changed before imports')


def claim_review(plan,path,expected):
    """Exclusive per-selective-plan duplicate receipt; never overwrites claims."""
    from protocol_v6 import ProtocolError
    review=T/'reviews'/str(plan['selective_plan']['scope_receipt']['scope']['experiment'])/plan['selective_plan']['scope_receipt']['scope']['design']
    claims=review/'selective_as01_v4_claims';claims.mkdir(exist_ok=True)
    target=claims/(plan['selective_plan']['plan_sha256']+'.json')
    try:
        with target.open('x') as f:json.dump(dict(plan=str(Path(path).resolve()),plan_sha256=expected,output=plan['output'],claimed_at=now()),f,indent=2)
    except FileExistsError as exc:
        raise ProtocolError('INTEGRITY_HALT selective plan already claimed; do not retry') from exc
    return target


def assert_task_admission(state,request):
    from protocol_v6 import ProtocolError
    key=str(request['experiment'])+request['design']
    if key in state.get('accounting_holds',{}):
        raise ProtocolError('INTEGRITY_HALT protected own-run accounting hold')
    loop=state.get('parallel_runs',{}).get(str(request['experiment']),{})
    reason=str(loop.get('stop_reason') or '')
    if loop.get('label')==request['design'] and any(word in reason for word in ('CANCEL','INTEGRITY','ACCOUNTING','HOST_EXIT','SPEND')):
        raise ProtocolError('INTEGRITY_HALT protected own-run outcome')
    if state.get('parallel_policy',{}).get('launch_hold') is True:
        raise ProtocolError('INTEGRITY_HALT launch hold active')


def validate_scope_binding(p,request,request_sha,prior,verify_artifact):
    from protocol_v6 import ProtocolError,digest
    selective=p['selective_plan'];scope=selective['scope_receipt'];audit=selective['admission_audit']
    for key,value in [('experiment',request['experiment']),('design',request['design']),('total_attempts',5),('feedback_released',False),('review_request_sha256',request_sha),('configuration_identity',request['configuration_identity'])]:
        if audit['scope'].get(key)!=value or scope['scope'].get(key)!=value:
            raise ProtocolError('INTEGRITY_HALT root scope belongs to another review boundary')
    for key,obj in [('scope_receipt',scope),('admission_audit',audit)]:
        path=p[key]
        if path not in p['artifact_hashes'] or verify_artifact(path,p['artifact_hashes'][path]) is not True or json.loads(Path(path).read_text())!=obj:
            raise ProtocolError('INTEGRITY_HALT external root scope/audit binding differs')
    if scope['prior_report_sha256']!=digest(prior):
        raise ProtocolError('INTEGRITY_HALT root scope original report differs')


def evidence_path_allowed(field,path,original,review_root,own_workspace):
    """Only own compiled-plan data may use the new independent work folder."""
    path=Path(path).resolve()
    if path.is_relative_to(Path(original).resolve()) or path.is_relative_to(Path(review_root).resolve()):return True
    return field=='prior_compiled' and path.is_relative_to(Path(own_workspace).resolve()/'plans')


def validate(path, expected):
    from protocol_v6 import select_plan,digest,ProtocolError
    import hashlib
    path=Path(path)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ProtocolError('Plan file changed')
    p=json.loads(path.read_text())
    if p.get('schema')!='selective-runtime-plan179-native-v6' or p.get('decisions')!=[169,170,171,172,174,175] or p.get('designer_calls')!=0:
        raise ProtocolError('Unknown execution scope')
    package=Path(p['source_package']).resolve()
    if package.parent not in (W,A/'candidates') or not package.name.startswith('RSS-pre-exp-supervised-'):
        raise ProtocolError('Unrecognized repair package root')
    # Verify source and pinned external bytes before importing any package code.
    before_import_guards(p)
    sys.path.insert(0,str(package))
    from mechascent.files import tree,sha
    from mechascent.config import read,load
    from mechascent.release import verify
    from mechascent.review_gate import configuration_identity
    from mechascent.runtime import load as runtime_load
    from mechascent.attempt_outcomes import IntegrityFailure
    state=read(W/'task.json')['adaptive_hillclimb206']
    if state['authorization']!=169 or any(k in state['status'] for k in ('STOP','CANCEL')):
        raise IntegrityFailure('INTEGRITY_HALT task not authorized')
    original=Path(p['original_run']).resolve()
    if not original.is_relative_to(T/'experiments'):
        raise IntegrityFailure('INTEGRITY_HALT original run outside campaign')
    status=read(original/'status.json')
    if status['status']!='AWAITING_SUPERVISOR_REVIEW' or status.get('feedback_released'):
        raise IntegrityFailure('INTEGRITY_HALT review boundary not pending')
    request_path=original/'review_request.json';request=read(request_path)
    if request.get('total_attempts')!=5 or request.get('experiment')!=207 or request.get('design') not in ('D0','D1','D2','D3','D4'):
        raise IntegrityFailure('INTEGRITY_HALT unknown own-run review boundary')
    assert_task_admission(state,request)
    review_root=T/'reviews'/str(request['experiment'])/request['design']
    original_plan_path=T/'preparation'/str(request['experiment'])/request['design']/'plan.json'
    original_plan=read(original_plan_path)
    batch_state=read(T/'state.json')
    if any(r.get('experiment')==request['experiment'] and r.get('design')==request['design'] and r.get('review_released') is True for r in batch_state.get('completed_evaluations',[])):
        raise IntegrityFailure('INTEGRITY_HALT already released review cannot be reevaluated')
    for receipt_path in review_root.rglob('review_receipt.json'):
        receipt=read(receipt_path)
        if receipt.get('experiment')==request['experiment'] and receipt.get('design')==request['design'] and receipt.get('decision')=='RELEASE_FEEDBACK':
            raise IntegrityFailure('INTEGRITY_HALT immutable feedback receipt already exists')
    if original!=T/'experiments'/str(request['experiment'])/request['design'] or Path(p['submission']).resolve()!=Path(request['work_snapshot']).resolve():
        raise IntegrityFailure('INTEGRITY_HALT own-run submission differs')
    for field in ('prior_report','prior_engineering','prior_compiled'):
        bound_path=Path(p[field]).resolve()
        if not evidence_path_allowed(field,bound_path,original,review_root,A):
            raise IntegrityFailure('INTEGRITY_HALT cross-run evidence refused')
    selective=p['selective_plan'];prior=read(p['prior_report']);profile=read(package/'designer_packet/criteria.json')
    if request['input_hashes']!=selective['old_binding']['input_hashes'] or sha(request['original_report'])!=request['original_report_sha256']:
        raise IntegrityFailure('INTEGRITY_HALT original report/input changed')
    oldraw=read(p['prior_engineering'])
    if oldraw.get('binding',{}).get('inputs')!=selective['old_binding']['input_hashes'] or oldraw.get('binding',{}).get('release')!=selective['old_binding']['release']:
        raise IntegrityFailure('INTEGRITY_HALT prior engineering input/version binding differs')
    def verified_artifact(path,expected_sha):
        if sha(path)!=expected_sha:raise IntegrityFailure('INTEGRITY_HALT selective audit evidence changed')
        return True
    validate_scope_binding(p,request,sha(request_path),prior,verified_artifact)
    reproduced=select_plan(prior,profile,selective['attribution'],selective['old_binding'],selective['new_binding'],selective['admission_audit'],selective['scope_receipt'],verified_artifact,selective['selected_criteria'])
    if reproduced!=selective:raise IntegrityFailure('INTEGRITY_HALT selective plan differs')
    must={str(N/'selective_172/protocol.py'),str(N/'selective_172/protocol_v2.py'),str(N/'selective_172/protocol_v3_proposal.py'),str(N/'selective_172/runtime_v3d_207/protocol_v3.py'),str(HERE/'protocol_v6.py'),str(HERE/'selective_worker.py'),str(HERE/'runner.py'),str(A/'runtime/evaluation_lease185.py'),str(A/'runtime/admission185.py'),str(N/'selective_172/runtime_native_207/protocol_v5.py'),p['admission_audit'],p['scope_receipt'],p['protocol_checks'],
          p['prior_report'],p['prior_engineering'],p['prior_compiled'],p['compatibility'],p['config'],p['runtime'],p['validation_checks'],p['repair_diff'],str(request_path),request['original_report'],str(original_plan_path),original_plan['config'],original_plan['runtime']}
    for diagnosis in selective['attribution']['criteria']:must.update(diagnosis['evidence_hashes'])
    must.update(selective['admission_audit']['evidence_hashes'])
    compatibility=read(p['compatibility']);must.update(compatibility.get('evidence_hashes',{}))
    if not must<=set(p['artifact_hashes']):raise IntegrityFailure('INTEGRITY_HALT incomplete artifact bindings')
    for artifact,expected_sha in p['artifact_hashes'].items():
        if sha(artifact)!=expected_sha:raise IntegrityFailure('INTEGRITY_HALT bound artifact changed: '+artifact)
    protocol_checks=read(p['protocol_checks'])
    if protocol_checks.get('status')!='PASS_PROTOCOL_ONLY' or any(sha(path)!=h for path,h in protocol_checks.get('implementation_sha256',{}).items()) or not {str(HERE/x) for x in ('protocol_v6.py','selective_worker.py','runner.py')}<=set(protocol_checks.get('implementation_sha256',{})):
        raise IntegrityFailure('INTEGRITY_HALT v3 protocol checks not implementation-bound')
    checks=read(p['validation_checks'])
    if checks.get('status') not in ('PASS','PASS_TARGETED_SCOPE') or checks.get('package_sha256')!=selective['new_binding']['package_sha256']:
        raise IntegrityFailure('INTEGRITY_HALT repair validation not package-bound')
    if verify()!=selective['new_binding']['release'] or digest(tree(package))!=selective['new_binding']['package_sha256']:
        raise IntegrityFailure('INTEGRITY_HALT repair source changed')
    oldpackage=Path(p['prior_source_package']).resolve()
    if oldpackage.parent not in (W,A/'candidates') or digest(tree(oldpackage))!=selective['old_binding']['package_sha256']:
        raise IntegrityFailure('INTEGRITY_HALT original source changed')
    if tree(p['submission'])!=selective['new_binding']['input_hashes']:
        raise IntegrityFailure('INTEGRITY_HALT unchanged submission differs')
    cfg=load(p['config']);oldcfg=read(p['original_config'])
    if Path(p['original_config']).resolve()!=Path(original_plan['config']).resolve() or Path(p['ledger']).resolve()!=Path(original_plan['ledger']).resolve() or read(p['runtime'])!=read(original_plan['runtime']):
        raise IntegrityFailure('INTEGRITY_HALT original shared ledger/config/runtime differs')
    if p['original_config'] not in p['artifact_hashes'] or configuration_identity(cfg)!=configuration_identity(oldcfg) or configuration_identity(cfg)!=request['configuration_identity']:
        raise IntegrityFailure('INTEGRITY_HALT budgets/model configuration changed')
    if cfg['evaluator']['seconds']!=2400 or cfg['evaluator']['model']!='gpt-6-astra' or cfg['evaluator']['reasoning']!='high':
        raise IntegrityFailure('INTEGRITY_HALT wrong evaluator limits/model')
    output=Path(p['output']).resolve()
    if not output.is_relative_to(review_root) or output.is_relative_to(Path(p['submission']).resolve()):
        raise IntegrityFailure('INTEGRITY_HALT invalid selective output root')
    from selective_worker import validate_reuse
    from protocol_v6 import select_jobs
    manifest=select_jobs(selective,read(p['prior_compiled'])['jobs'],read(p['prior_engineering']))
    def check_artifact(artifact,expected_sha):
        if sha(artifact)!=expected_sha:raise IntegrityFailure('INTEGRITY_HALT compatibility evidence changed')
        return True
    validate_reuse(selective,manifest,compatibility,check_artifact)
    return p,cfg,runtime_load(p['runtime'])


def native(h,p):
    from mechascent.files import write
    from mechascent.config import read
    from mechascent.runtime import CANONICAL
    from mechascent.release import SOURCE
    from mechascent.attempt_outcomes import protected,IntegrityFailure
    folder=h.output/'selected_native';request=h.output/'selective_request.json'
    control={k:p[k] for k in ('source_package','submission','selective_plan','prior_report','prior_engineering','prior_compiled','compatibility','artifact_hashes')}
    control.update(output=str(folder),failure_path=str(h.output/'native_failure.json'))
    write(request,control)
    runtime=Path(CANONICAL['freecad'])
    env=dict(PATH='/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',QT_QPA_PLATFORM='offscreen',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',
        PYTHONPATH=':'.join([p['source_package'],str(HERE),str(runtime/'usr/lib'),str(SOURCE),str(SOURCE/'evaluator/engine'),CANONICAL['baseline'],CANONICAL['baseline']+'/helpers']),
        XDG_CACHE_HOME=str(h.output/'cache'),XDG_CONFIG_HOME=str(h.output/'config'),TMPDIR=str(h.output))
    # Even when sourcing is enabled, native geometry has no network or key pipe.
    cmd=['bwrap','--die-with-parent','--unshare-net','--ro-bind','/','/','--bind',str(h.output),str(h.output),
        '--','/usr/bin/prlimit','--as='+str(8*1024**3),'--',str(runtime/'AppRun'),'python',str(HERE/'selective_worker.py'),str(request)]
    with (h.output/'native.log').open('w') as log:
        process=subprocess.Popen(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:process.wait(timeout=max(.01,h.deadline-time.monotonic()))
        except BaseException:
            if process.poll() is None:os.killpg(process.pid,signal.SIGKILL)
            process.wait();raise
    failure=Path(control['failure_path'])
    if failure.exists():
        issue=read(failure)
        if protected(issue) or issue.get('error_type') in ('KeyboardInterrupt','SystemExit'):
            raise IntegrityFailure('INTEGRITY_HALT protected native failure; see bound native_failure.json')
    if process.returncode:raise RuntimeError('Selective native worker failed; original log retained')
    h.integrity()
    return read(folder/'response.json')


def child(p,cfg,keys):
    from mechascent.files import write
    from mechascent.config import read
    from mechascent.harness import Harness,report_from_raw
    from mechascent.rss_scoring import project
    from mechascent.api import BudgetedAPI
    from mechascent.attempt_outcomes import IntegrityFailure
    from protocol_v6 import merge_reports
    target=Path(p['output'])/'evaluation';selected=p['selective_plan']['selected_criteria'];sourcing='SRC-01' in selected
    api=BudgetedAPI(p['ledger'],cfg['provider_caps_usd'],target.parent/'evaluation_api') if sourcing else None
    h=Harness(p['submission'],target,cfg,time.monotonic()+cfg['evaluator']['seconds'],api=api,keys=keys)
    h.call('prepare_checks',{'normalizations':[]})
    if h.raw.get('status')!='READY' and h.raw.get('independent_checks_available') is not True:
        raise IntegrityFailure('INTEGRITY_HALT selective compile admission differs')
    response=native(h,p)
    prior=read(p['prior_report']);rows=copy.deepcopy(prior['criteria']);new={r['id']:r for r in response['selected_criteria']}
    rows=[new.get(r['id'],r) for r in rows]
    from execution import criterion_report
    h.raw=response['engineering'];h.raw['benchmark_report']=criterion_report(rows,'benchmark')
    h.raw['binding']=dict(inputs=h.before,release=h.binding,tool='selective_repair172',plan_sha256=p['selective_plan']['plan_sha256'])
    if sourcing:
        from mechascent.agent_sourcing import mark_pending
        from mechascent.sourcing_route import finish_if_ready
        h.raw=mark_pending(h.raw);h.engine_started=True
        result=finish_if_ready(h,dict(input=0,cached_input=0,output=0))
        if result is None:
            result=report_from_raw(h.raw,h.criteria)
            result.update(release=h.binding,input_hashes=h.before,reason='Selected sourcing remained unsupported; no unrelated sourcing or mechanical rerun')
    else:
        result=report_from_raw(h.raw,h.criteria)
        result.update(release=h.binding,input_hashes=h.before)
    result['release']=h.binding;result['input_hashes']=h.before
    result['elapsed_seconds']=time.monotonic()-h.started
    profile=read(Path(p['source_package'])/'designer_packet/criteria.json')
    def verified_artifact(path,expected):
        from mechascent.files import sha
        if sha(path)!=expected:raise IntegrityFailure('INTEGRITY_HALT merge evidence changed')
        return True
    accepted,audit=merge_reports(p['selective_plan'],prior,result,profile,project,read(p['prior_engineering']),h.raw,verified_artifact)
    # Keep the exact objects hashed by merge_reports. Metadata and personal
    # review are separate artifacts and cannot silently mutate their bindings.
    write(target/'execution_receipt.json',dict(elapsed_seconds=time.monotonic()-h.started,
        new_designer_calls=0,executed_jobs=response['manifest']['selected_jobs'],reused_jobs=response['manifest']['reused_jobs'],
        old_report=p['prior_report'],native_result=str(target/'selected_native/response.json'),personal_review_approved=False))
    write(target/'candidate_report.json',result)
    write(target/'engineering_report.json',h.raw)
    write(target/'raw_projection_input.json',accepted['raw_evaluation'])
    write(target/'merge_audit.json',audit);write(target/'result.json',accepted)
    h.integrity();return accepted


def launch(path,expected,check_only=False):
    # Freeze caller-relative meaning before a child runtime changes its cwd.
    path=Path(path).resolve()
    p,cfg,rt=validate(path,expected)
    if check_only:print('PASS_SELECTIVE_PLAN_NO_API_NO_EXECUTION');return
    from mechascent.files import write
    from mechascent.config import read
    from mechascent.runtime import command,doctor
    from mechascent.attempt_outcomes import protected,IntegrityFailure
    from mechascent.agent.common import Cancelled
    sys.path.insert(0,str(N))
    from evaluation_lease185 import serial_evaluation
    root=Path(p['output']);root.parent.mkdir(parents=True,exist_ok=True)
    with (Path(path).parent/'selective_launch.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        root.mkdir(exist_ok=False)
        claim_review(p,path,expected)
        state=dict(status='PREFLIGHT',started_at=now(),designer_calls=0,plan_sha256=expected);write(root/'status.json',state)
        try:
            write(root/'runtime_preflight.json',doctor(p['runtime']))
            def execute():
                validate(path,expected)
                state.update(status='EVALUATING_SELECTED_CRITERIA',evaluation_started_at=now());write(root/'status.json',state)
                keys={}
                try:
                    if 'SRC-01' in p['selective_plan']['selected_criteria']:
                        os.environ['DBUS_SESSION_BUS_ADDRESS']='unix:path=/run/user/'+str(os.getuid())+'/bus'
                        spec=importlib.util.spec_from_file_location('selective172_store',W/'credential_access_099/store.py')
                        store=importlib.util.module_from_spec(spec);spec.loader.exec_module(store);keys=store.load_required(cfg)
                    validate(path,expected)
                    cmd=command(rt,[root,Path(p['ledger']).parent],['/usr/bin/python3','-B',str(HERE/'runner.py'),'--child',str(path),'--plan-sha256',expected])
                    if 'SRC-01' not in p['selective_plan']['selected_criteria']:cmd.insert(1,'--unshare-net')
                    with (root/'child.log').open('w') as log:
                        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,text=True,start_new_session=True)
                        try:proc.communicate(json.dumps(keys),timeout=cfg['evaluator']['seconds']+15)
                        except BaseException:
                            if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL)
                            proc.wait();raise
                    if proc.returncode:
                        failure=read(root/'child_failure.json') if (root/'child_failure.json').exists() else {}
                        if protected(failure):raise IntegrityFailure('INTEGRITY_HALT protected selective child')
                        raise RuntimeError('Selective child failed; original and checkpoint evidence retained')
                    return read(root/'evaluation/result.json')
                finally:keys.clear()
            result=serial_evaluation(execute,T,root/'evaluation_queue.json',threading.Event(),Cancelled)()
            validate(path,expected)
            state.update(status='SELECTIVE_REEVALUATION_PROVISIONAL_AUDIT_PENDING',provisional_score=result['score'],accepted_final_score=None,unresolved_criteria=result['score_projection']['unresolved_criteria'],feedback_release_allowed=False,final_score_approval_allowed=False,finished_at=now(),personal_review_approved=False)
        except BaseException as exc:
            state.update(status='STOPPED' if isinstance(exc,(KeyboardInterrupt,SystemExit)) or type(exc).__name__ in ('IntegrityFailure','AccountingFault','SpendLimit','Cancelled') or str(exc).startswith(('INTEGRITY_HALT','Protected outcome at ')) else 'REEVALUATION_FAILED_AUDIT_PENDING',
                error_type=type(exc).__name__,finished_at=now(),personal_review_approved=False)
            raise
        finally:write(root/'status.json',state)
        print(json.dumps(state))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan');parser.add_argument('--plan-sha256',required=True)
    parser.add_argument('--check',action='store_true');parser.add_argument('--child');args=parser.parse_args()
    if args.child:
        keys={};p=None
        try:
            p,cfg,_=validate(args.child,args.plan_sha256);keys=json.loads(sys.stdin.read(65537));child(p,cfg,keys)
        except BaseException as exc:
            if p:
                from mechascent.files import write
                from protocol_v6 import ProtocolError
                kind='IntegrityFailure' if isinstance(exc,ProtocolError) and str(exc).startswith('Protected outcome at ') else type(exc).__name__
                write(Path(p['output'])/'child_failure.json',dict(error_type=kind,reason=str(exc)))
            raise
        finally:keys.clear()
    else:
        if not args.plan:parser.error('--plan required')
        launch(args.plan,args.plan_sha256,args.check)


if __name__=='__main__':main()
