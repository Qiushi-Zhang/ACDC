import copy
import json
import math
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from .config import ROOT, read
from .files import tree, write, digest
from .release import SOURCE, verify
from .evaluate import evaluate_via_runtime
from .api import BudgetedAPI, native_provider
from .agent.designer import DesignerStage
from .agent.engine import copy_tree
from .agent.efficient import OPT_ENVIRONMENT
from .agent.common import BudgetStop, now, redact
from .agent import sandbox
from .submission_policy import can_continue, POLICY
from .attempt_outcomes import (POLICY as ATTEMPT_POLICY, IntegrityFailure,
    PROTECTED, protected, failure_report, validate_report, campaign_status)

REQUIRED = ['assembly.step','assembly.FCStd','build.py','bom.csv','design_manifest.json',
    'structural_interfaces.json','fit_table.json','assembly_plan.json','rotational_support.json',
    'assembly_guide.md','design_notes.txt','reflection.md','purchase_bom.csv','purchase_unit_groups.json',
    'inertia_map.json','print_orientation.json','external_mounting.json','external_mounting.step','design_policy.json','submission_contract.json','operating_kinematics.json']

def select_best(records):
    from .unresolved_score import rankable
    from .rss_scoring import rankable as rss_rankable
    eligible = [r for r in records if (can_continue(r) or rankable(r) or rss_rankable(r)) and type(r['score']) in (int,float)
                and math.isfinite(r['score']) and 0 <= r['score'] <= 100]
    # A valid zero-point design wins a tie with a rejected submission. If all
    # submissions are rejected, retain the earliest zero as the repair baseline.
    return max(eligible,key=lambda r:(r['score'], r['status']=='COMPLETE'))['design'] if eligible else None

def feedback(report):
    result = {k:report[k] for k in ('status','score','feasible','criteria','coverage','release','elapsed_seconds','paid_calls')}
    for k in ('scoring_policy','score_projection','raw_evaluation','submission_rejection','benchmark_decisions','benchmark_coverage','diagnostics','attempt_failure','continuation_policy'):
        if k in report:result[k]=copy.deepcopy(report[k])
    return result

class Experiment(DesignerStage):
    final_handoff_once = True
    def __init__(self, config, runtime, root, ledger, keys):
        if config.get('evaluation_mode') != 'typed_programmatic':
            raise ValueError('New129 experiments require typed_programmatic before any designer/API activity')
        from .runtime import verify_numerical
        numerical_identity = verify_numerical(runtime)
        self.original = copy.deepcopy(config); self.cfg = copy.deepcopy(config)
        self.cfg['designer']['provider'] = native_provider(config['designer']['provider'])
        self.root = Path(root).resolve(); self.root.mkdir(parents=True, exist_ok=False)
        self.keys = keys; self.cancel = threading.Event(); self.release = verify()
        self.runtime=runtime; self.ledger=ledger
        sandbox.SETTINGS = runtime
        self.api = BudgetedAPI(ledger, config['provider_caps_usd'], self.root/'api_calls')
        self.state = dict(status='PREPARED', stages={}, events=[], records=[], best_design=None,
                          designs_total=config['revisions']+1, revisions=config['revisions'])
        self.controller_hashes = controller_hashes()
        write(self.root/'experiment.json', config)
        write(self.root/'freeze.json', dict(release=self.release, controller=self.controller_hashes,
              config_sha256=digest(config), runtime=runtime, numerical_runtime=numerical_identity, budget_ledger=str(Path(ledger).resolve()),
              submission_failure_policy=POLICY, attempt_failure_policy=ATTEMPT_POLICY))
        self.save()

    def save(self):
        write(self.root/'status.json', self.state)

    def event(self, kind, message, stage=None):
        row = dict(time=now(),kind=kind,message=redact(message,self.keys.values()),stage=stage)
        self.state['events'] = (self.state['events'] + [row])[-120:]
        with (self.root/'events.jsonl').open('a') as f:
            f.write(json.dumps(row)+'\n')
        self.save()

    def inputs(self, name, role, current=None, prior=None, submission_complete=True):
        stage = self.root/'private'/name; inp = stage/'inputs'
        copy_tree(ROOT/'designer_packet', inp)
        write(inp/'contract.json', dict(role='design',iteration=name,required_files=REQUIRED,
              best_design=self.state['best_design'],total_designs=self.state['designs_total']))
        (inp/'environment.md').write_text(OPT_ENVIRONMENT+'\nNo shell networking, FEM, other models, or hidden evaluator files.\n')
        write(inp/'active_release.json', {'source_sha256': self.release['source_sha256']})
        for label, design, report in prior or []:
            dst = inp/'previous'/label
            copy_tree(design, dst/'design')
            from .feedback import make, render
            diagnostic = report.get('diagnostics') or make(report)
            if diagnostic.get('engineering_sha256'):
                raw = read(Path(report['engine_report']))
                if digest(raw) != diagnostic['engineering_sha256']:
                    raise RuntimeError('Feedback engineering evidence binding changed')
                write(dst/'engineering_evidence.json', raw)
            write(dst/'evaluation.json', feedback(report))
            write(dst/'feedback.json', diagnostic)
            (dst/'feedback.txt').write_text(render(diagnostic))
        (inp/'hillclimbing.txt').write_text('D0 is fresh and has no prior design. Later designs receive only this experiment\'s prior submissions and reports. Improve the best scored design; all attempts, including regressions, are recorded. If none is scored, use the latest available own-run work as the revision starting point. A failed designer attempt may contain incomplete work, not an accepted submission. Read previous/*/feedback.txt first, then feedback.json and referenced full evidence in evaluation.json or engineering_evidence.json. Distinguish policy zeros, measured failures and evaluator errors. Unresolved scores are unknown and are excluded from best-score ranking. Each failed attempt consumes its scheduled slot; there are no replacement attempts. Best so far: '+str(self.state['best_design'])+'\n')
        if getattr(self,'original',{}).get('report_score_policy')=='unresolved-criterion-zero190-v1':
            text=(inp/'hillclimbing.txt').read_text().replace('Unresolved scores are unknown and are excluded from best-score ranking.', 'Reported scores sum resolved criterion contributions out of100; each unresolved criterion contributes zero by policy, with no renormalization. Raw unresolved states and causes remain in feedback. Use the reported score for best-so-far ranking; a policy zero is not measured physical failure.')
            (inp/'hillclimbing.txt').write_text(text)
        if getattr(self,'original',{}).get('report_score_policy')=='rss-pre-exp-verified-credit-v1':
            text=(inp/'hillclimbing.txt').read_text().replace('Unresolved scores are unknown and are excluded from best-score ranking.', 'RSS-pre-exp preserves all verified criterion and occurrence credit. Unresolved credit contributes0 out of100 without renormalization. Use the reported total for best-so-far ranking. Read every unresolved/checking error in previous feedback and improve the design to correct submission violations or avoid unsupported processing when possible, while satisfying every published requirement. Policyzero is not a measured failure; evaluator errors are not automatically your fault.')
            (inp/'hillclimbing.txt').write_text(text)
        if hasattr(self,'supervised'):
            with (inp/'hillclimbing.txt').open('a') as note:
                note.write('Each prior evaluation was independently reviewed before this iteration. Evaluator corrections may change the release between iterations; each report retains its exact release identity and error causes. Use only the supplied own-run feedback. Unresolved credit remains zero, and genuine physical failures remain failures.\n')
        write(stage/'input_manifest.json', dict(files=tree(inp),prior_designs=[x[0] for x in prior or []]))
        return stage, inp, REQUIRED

    def snapshot(self, stage, name, role, required, sandbox, deadline, final):
        if time.monotonic() >= deadline:
            raise BudgetStop('Submission after deadline')
        sandbox.call('stop_jobs', {})
        source = stage/'workspace/submission'; before = tree(source)
        # A final hand-in ends design work, even if admission will reject it.
        # Freeze the original bytes; the evaluator owns the typed rejection,
        # its exact reasons and the existing zero/continue policy.
        if final:
            dest = self.root/'submissions'/name/uuid.uuid4().hex[:12]
            copy_tree(source, dest)
            if tree(source) != before or tree(dest) != before:
                raise IntegrityFailure('Submission mutated during final hand-in')
            write(dest.parent/(dest.name+'.json'), dict(files=before, final=True,
                handoff_policy='final-handoff-once-v1', admission_status='PENDING_EVALUATOR',
                engineering_acceptance=False))
            for p in dest.rglob('*'):
                p.chmod(0o555 if p.is_dir() else 0o444)
            dest.chmod(0o555)
            return dest
        missing = set(required)-set(before)
        if missing:
            raise ValueError('Missing required files: '+', '.join(sorted(missing)))
        remaining = deadline-time.monotonic()
        if remaining <= 0: raise BudgetStop('Admission deadline')
        checked = subprocess.run([sys.executable,'-B',str(SOURCE/'evaluator/cli.py'),'preflight',str(source),
                                  '--scope','benchmark'],capture_output=True,text=True,timeout=remaining)
        if checked.returncode not in (0,2):
            raise RuntimeError('Frozen admission process failed')
        admission = json.loads(checked.stdout)
        if admission['status'] == 'REJECTED_INPUT':
            raise ValueError('Contract fields: '+json.dumps(admission.get('issues',[]))[:5000])
        if admission['status']=='CAPABILITY_ERROR':raise ValueError('Unsupported declared capability: '+json.dumps(admission.get('capability_errors',[]))[:5000])
        if admission['status'] not in ('READY',):
            raise RuntimeError('Unexpected admission status')
        geometry = sandbox.call('validate_step', {'path':'/workspace/submission/assembly.step'})
        if geometry.get('error'): raise ValueError(geometry['error'])
        dest = self.root/'submissions'/name/uuid.uuid4().hex[:12]
        copy_tree(source,dest)
        if tree(source)!=before or tree(dest)!=before:
            raise IntegrityFailure('Submission mutated during freeze')
        write(dest.parent/(dest.name+'.json'),dict(files=before,admission=admission,final=final))
        for p in dest.rglob('*'):
            p.chmod(0o555 if p.is_dir() else 0o444)
        dest.chmod(0o555)
        return dest

    def check_integrity(self, source=None, before=None):
        if verify()!=self.release or controller_hashes()!=self.controller_hashes:
            raise IntegrityFailure('Frozen experiment code changed; no hot fixes')
        if source is not None and tree(source)!=before:
            raise IntegrityFailure('Frozen submission changed during evaluation')

    def failed_work(self, label):
        """Preserve only this closed stage's work; never evaluate it as a hand-in."""
        source=self.root/'private'/label/'workspace/submission'
        dest=self.root/'failed_attempts'/label/'work'
        before=tree(source) if source.is_dir() else {}
        if source.is_dir():copy_tree(source,dest)
        else:dest.mkdir(parents=True,exist_ok=False)
        if tree(dest)!=before or (source.is_dir() and tree(source)!=before):
            raise IntegrityFailure('Failed-stage work changed while copying')
        write(dest.parent/'manifest.json',dict(files=before,submitted=False))
        for p in dest.rglob('*'):p.chmod(0o555 if p.is_dir() else 0o444)
        dest.chmod(0o555)
        return dest

    def record_attempt(self, label, design, report, path, submitted=True):
        if self.original.get('report_score_policy')=='rss-pre-exp-verified-credit-v1':
            from .rss_scoring import project,feedback as rss_feedback
            original_path=Path(path);raw={};reporting_errors=[]
            checkpoint=Path(report['engine_report']) if isinstance(report.get('engine_report'),str) else original_path.parent/'engineering_report.json'
            if checkpoint.is_file():
                try:
                    raw=read(checkpoint)
                    from .rss_scoring import recover
                    report,recovery_errors=recover(report,raw,read(ROOT/'designer_packet/criteria.json'),tree(design),self.release)
                    reporting_errors.extend(recovery_errors)
                    report['engine_report']=str(checkpoint)
                except (OSError,ValueError,TypeError) as exc:
                    reporting_errors.append(dict(attribution='CHECKER_PROCESSING_FAILURE',reason='Full engineering report unreadable',error_type=type(exc).__name__,error=redact(str(exc),self.keys.values())))
            report=project(report,read(ROOT/'designer_packet/criteria.json'),raw)
            report['score_projection']['raw_report_path']=str(original_path)
            report['reporting_errors']=reporting_errors
            report['diagnostics']=rss_feedback(report,raw)
            path=original_path.parent/'scored_result.json';write(path,report)
        if self.original.get('report_score_policy')=='unresolved-criterion-zero190-v1':
            from .unresolved_score import project
            from .feedback import make
            original_path=Path(path)
            report=project(report,read(ROOT/'designer_packet/criteria.json'))
            report['score_projection']['raw_report_path']=str(original_path)
            raw=read(Path(report['engine_report'])) if report.get('engine_report') else None
            report['diagnostics']=make(report,raw)
            path=original_path.parent/'scored_result.json'
            write(path,report)
        record=dict(design=label,status=report['status'],score=report['score'],
            feasible=report['feasible'],elapsed_seconds=report['elapsed_seconds'],
            submission=str(design) if submitted else None,work_snapshot=str(design),
            submitted=submitted,report=str(path),continuation_policy=ATTEMPT_POLICY)
        for k in ('scoring_policy','score_projection','submission_rejection','benchmark_decisions','benchmark_coverage','diagnostics','attempt_failure'):
            if k in report:record[k]=copy.deepcopy(report[k])
        self.state['records'].append(record)
        self.state['best_design']=select_best(self.state['records']);self.save()
        if not can_continue(report):
            self.event('attempt_error_continued',label+' recorded with evaluation errors; scoring policy retained; next configured slot only, no retry',label)
        return report

    def await_supervisor(self,label,report):
        from .review_gate import pending_request
        history=self.supervised['history']
        request=pending_request(self.supervised['experiment'],self.original,label,
            self.state['records'][-1],report,history[-1] if history else None)
        write(self.root/'review_request.json',request)
        self.state.update(status='AWAITING_SUPERVISOR_REVIEW',review_request=str(self.root/'review_request.json'),
            schedule_complete=False,feedback_released=False)
        self.save()

    def run(self, seed=None, supervised=None):
        self.state['status']='RUNNING'; self.save(); prior=[]
        try:
            start=0; regrade={}
            if supervised is not None:
                if seed is not None:raise IntegrityFailure('Supervised history cannot mix with legacy continuation')
                from .review_gate import load_history
                records,prior,reviews=load_history(supervised['history'],supervised['experiment'],self.original,
                    read(ROOT/'designer_packet/criteria.json')['criteria'])
                start=len(records)
                self.supervised=copy.deepcopy(supervised)
                self.state['records']=records
                self.state['stages']={r['design']:copy.deepcopy(r['designer_stage']) for r in reviews}
                self.state['best_design']=select_best(records)
                self.state['supervised_experiment']=supervised['experiment']
                write(self.root/'reviewed_history.json',supervised)
                self.save()
            if seed is not None and seed.get('schema')=='authorized-regrade-submitted-designs-v3':
                from .continuation import verify_seed,bind_experiment
                verify_seed(seed)
                if bind_experiment(seed['previous_run'],self.original,
                        allow_evaluator_call_limit_increase=seed.get('authorized_resource_change') is not None,
                        regrade_all_submitted=True)!=seed:
                    raise ValueError('Regrade continuation plan does not replay')
                regrade={r['design']:r for r in seed['submitted_designs']}
                write(self.root/'continuation.json',seed)
            if seed is not None and seed.get('schema')=='authorized-unchanged-design-reevaluation-v2':
                from .continuation import verify_seed
                verify_seed(seed);start=seed['start_index']
                # Bind the seed back to this exact config and all prior reports;
                # callers cannot forge a starting index or skip a design.
                from .continuation import bind_experiment
                if bind_experiment(seed['previous_run'],self.original,
                        allow_evaluator_call_limit_increase=seed.get('authorized_resource_change') is not None)!=seed:
                    raise ValueError('Continuation plan does not replay')
                write(self.root/'continuation.json',seed)
                for row in seed['prior_rejections']:
                    label=row['design'];report=read(row['report'])
                    design=self.root/'submissions'/label/'continued_original'
                    copy_tree(Path(row['source']),design)
                    if tree(design)!=row['files']:raise RuntimeError('Prior submission copy changed')
                    for item in design.rglob('*'):item.chmod(0o555 if item.is_dir() else 0o444)
                    design.chmod(0o555)
                    target=self.root/'evaluations'/label/'result.json';write(target,report)
                    self.state['records'].append(dict(design=label,status=report['status'],score=report['score'],
                        feasible=report['feasible'],elapsed_seconds=0,submission=str(design),report=str(target),
                        scoring_policy=report['scoring_policy'],submission_rejection=report['submission_rejection'],
                        carried_prior_admission_zero=True,previous_report=row['report'],release=report['release']))
                    self.state['stages'][label]=dict(status='SUBMITTED',reused_prior_submission=True,calls=0,tools=0,previous_stage=row['previous_designer_stage'])
                    prior.append((label,design,report))
                self.state['best_design']=select_best(self.state['records']);self.save()
            if seed is not None and seed.get('schema')=='authorized-terminal-final-handoff-v1':
                from .final_handoff import bind_terminal, verify_terminal
                verify_terminal(seed)
                if bind_terminal(seed['previous_run'],self.original)!=seed:
                    raise ValueError('Terminal hand-in binding does not replay')
                start=seed['start_index']
            for i in range(start,self.original['revisions']+1):
                if self.cancel.is_set():
                    self.state['status']='CANCELLED';self.save();return
                self.check_integrity()
                label='D'+str(i)
                reuse=regrade.get(label) if regrade else seed if i==start else None
                if reuse is not None:
                    from .continuation import verify_seed
                    verify_seed(seed)
                    original=Path(reuse['source']) if regrade else verify_seed(seed)

                    design=self.root/'submissions'/label/'continued_original'
                    copy_tree(original,design)
                    if tree(design)!=reuse['files']:raise RuntimeError('Continuation copy changed')
                    for item in design.rglob('*'):item.chmod(0o555 if item.is_dir() else 0o444)
                    design.chmod(0o555)
                    write(self.root/'continuation.json',seed)
                    stage=dict(status='SUBMITTED',role='design',model=self.original['designer']['model'],
                               reasoning=self.original['designer']['reasoning'],calls=0,tools=0,
                               reused_prior_submission=True,source=str(original),submission=str(design),
                               previous_stage=reuse['previous_designer_stage'])
                    self.state['stages'][label]=stage
                    self.event('authorized_reevaluation','Re-evaluate exact previous '+label+' under versioned correction; no repeated designer call',label)
                else:
                    try:
                        design, stage = self.stage(label,'design',prior=prior)
                    except Exception as exc:
                        if type(exc).__name__ in PROTECTED:raise
                        design=None
                        stage=dict(status='ERROR',error_type=type(exc).__name__,error=redact(str(exc),self.keys.values()))
                        self.state['stages'][label]=stage
                self.check_integrity()
                if self.cancel.is_set() or protected(stage):
                    self.state['status']='CANCELLED' if self.cancel.is_set() or stage.get('status')=='CANCELLED' else 'STOPPED_PROTECTED_'+stage.get('error_type','ERROR')
                    self.save();return
                if stage['status'] != 'SUBMITTED' or design is None:
                    design=self.failed_work(label)
                    report=failure_report('designer',stage,self.release,stage.get('elapsed_seconds',0))
                    target=design.parent/'result.json';write(target,report)
                    report=self.record_attempt(label,design,report,target,submitted=False)
                    prior.append((label,design,report))
                    if supervised is not None:
                        self.await_supervisor(label,report);return
                    continue
                target=self.root/'evaluations'/label/'result.json'
                before=tree(design);started=time.monotonic();report=None
                try:
                    report=evaluate_via_runtime(design,target.parent,self.original,self.runtime,self.ledger,self.keys)
                    if isinstance(report,dict) and (('release' in report and report['release']!=self.release) or ('input_hashes' in report and report['input_hashes']!=before)):
                        raise IntegrityFailure('Evaluator report source/input binding changed')
                    validate_report(report)
                except Exception as exc:
                    if type(exc).__name__ in PROTECTED:raise
                    self.check_integrity(design,before)
                    child_failure=target.parent/'failure.json'
                    detail=dict(error_type=type(exc).__name__,reason=redact(str(exc),self.keys.values()),
                                original_report=str(target),child_failure=str(child_failure))
                    if child_failure.is_file():
                        try:child=read(child_failure)
                        except (ValueError,OSError):child={}
                        if protected(child):
                            self.state.update(status='STOPPED_PROTECTED_'+child.get('error_type','ERROR'));self.save();return
                    original_report=report
                    report=failure_report('evaluator',detail,self.release,time.monotonic()-started)
                    if self.original.get('report_score_policy')=='rss-pre-exp-verified-credit-v1' and isinstance(original_report,dict) and original_report.get('release')==self.release and original_report.get('input_hashes')==before:
                        # Salvage independent bound rows even if another row/envelope is malformed.
                        if isinstance(original_report.get('criteria'),list):report['criteria']=copy.deepcopy(original_report['criteria'])
                        report['raw_failed_report']=copy.deepcopy(original_report)
                        if original_report.get('feasible') is False:report['feasible']=False

                    checkpoint=target.parent/'engineering_report.json'
                    if checkpoint.is_file():
                        try:
                            raw=read(checkpoint)
                            binding=raw.get('binding',{})
                            if self.original.get('report_score_policy')=='rss-pre-exp-verified-credit-v1' and (not isinstance(binding,dict) or not {'inputs','release'}<=set(binding)):
                                raise ValueError('Saved checkpoint lacks source/input binding; no credit recovered')
                            if binding.get('inputs')!=before or binding.get('release')!=self.release:
                                raise IntegrityFailure('Saved engineering checkpoint binding changed')
                            from .harness import report_from_raw
                            criteria=read(ROOT/'designer_packet/criteria.json')['criteria']
                            if self.original.get('report_score_policy')=='rss-pre-exp-verified-credit-v1':
                                from .rss_scoring import recover
                                report,recovery_errors=recover(report,raw,read(ROOT/'designer_packet/criteria.json'),before,self.release)
                                if recovery_errors:report['attempt_failure']['checkpoint_recovery_errors']=recovery_errors
                                partial=dict(criteria=report.get('criteria',[]),coverage={'criterion_decisions_complete':False},feasible=report.get('feasible'))
                            else:partial=report_from_raw(raw,criteria)
                            report.update(criteria=partial['criteria'],coverage=partial['coverage'],
                                feasible=False if partial['feasible'] is False else None,engine_report=str(checkpoint))
                            report['coverage']['criterion_decisions_complete']=False
                            if self.original.get('report_score_policy')!='rss-pre-exp-verified-credit-v1':
                                from .feedback import make
                                report['diagnostics']=make(report,raw)
                        except (OSError,ValueError,KeyError,TypeError,AttributeError) as invalid:
                            report['attempt_failure']['checkpoint_error']=str(invalid)
                    # Keep every original result/checkpoint untouched on a crash.
                    target=target.parent/'controller_result.json';write(target,report)
                self.check_integrity(design,before)
                if protected(report):
                    self.state['status']='STOPPED_PROTECTED_EVALUATOR';self.save();return
                if self.cancel.is_set():
                    self.state['status']='CANCELLED';self.save();return
                report=self.record_attempt(label,design,report,target)
                prior.append((label,design,report))
                if supervised is not None:
                    self.await_supervisor(label,report);return
            self.state['status']=campaign_status(self.state['records'])
            self.state['schedule_complete']=len(self.state['records'])==self.state['designs_total']
            self.state['reported_scores_complete']=self.state['schedule_complete'] and all(type(r.get('score')) in (int,float) and math.isfinite(r['score']) for r in self.state['records'])
        except BaseException as exc:
            self.state.update(status='ERROR',error_type=type(exc).__name__,reason=redact(str(exc),self.keys.values()))
            raise
        finally:
            self.state['budget']=self.api.ledger.snapshot(); self.save()

def controller_hashes():
    result={}
    sources={'mechascent':Path(__file__).resolve().parent}
    sources.update({k:ROOT/k for k in ('packet','designer_packet','config','design_checks')})
    for directory,source in sources.items():
        for p in sorted(source.rglob('*')):
            if directory=='mechascent' and 'bundle' in p.relative_to(source).parts:continue
            if p.is_file() and '__pycache__' not in p.parts and not p.name.endswith('.local.json'):
                from .files import sha
                result[directory+'/'+str(p.relative_to(source))]=sha(p)
    return result
