"""Separate unresolved FR-02 selective integration. Pure protocol only.
Admits only a reviewed bearing-support coverage gap; all resolved rows
and previous selective mass correction remain exact. No feedback approval.
"""
import copy
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
import protocol_v2 as v2
from runtime_v3c import protocol_v3 as previous_v3
from runtime_as01_owner210 import protocol_v4 as previous_v4
SCHEMA='selective-unresolved-fr182-v5'
ProtocolError=v2.ProtocolError
digest=v2.digest
_clean=v2._clean
_require=v2._require
_same=v2._same
_rows=v2._rows
_projected=v2._projected
_occurrence=v2._occurrence
_sourcing_units=v2._sourcing_units
_projection_equal=v2._projection_equal


def select_plan(prior_report,profile,attribution,old_binding,new_binding,audit,scope_receipt,verify_artifact,selected=None):
    """Admit an unresolved FR-02 contract adjudication, never a final score."""
    base=v2.select_plan(prior_report,profile,attribution,old_binding,new_binding,selected)
    _require(base['selected_criteria']==['FR-02'] and base['producer_methods']==['bearing_support'],
             'This runtime is validated only for unresolved FR-02 / bearing_support')
    _clean(audit);_clean(scope_receipt)
    _require(callable(verify_artifact), 'Artifact verifier required')
    _require(audit.get('schema')=='unresolved-fr-admission182-v1' and
             audit.get('prior_report_sha256')==digest(prior_report) and
             audit.get('criteria')==['FR-02'] and audit.get('diagnosis_review_complete') is True and
             audit.get('confirmed_local_design_failure') is True and
             audit.get('confirmed_evaluator_coverage_gap') is True,
             'Missing reviewed unresolved FR-02 admission')
    _require(scope_receipt.get('schema')=='explicit-unresolved-fr-scope182-v1' and
             scope_receipt.get('scope')==audit.get('scope') and
             scope_receipt.get('prior_report_sha256')==digest(prior_report) and
             scope_receipt.get('admission_audit_sha256')==digest(audit) and
             scope_receipt.get('selected_criteria')==['FR-02'] and
             scope_receipt.get('reviewer_role') in ('ROOT_SUPERVISOR','DELEGATED_EXPERIMENT_SUPERVISOR') and
             scope_receipt.get('execution_scope')=='SELECTIVE_REEVALUATION_ONLY' and
             scope_receipt.get('execution_authorized') is True and
             scope_receipt.get('final_score_approval_allowed') is False and
             scope_receipt.get('feedback_release_allowed') is False,
             'Explicit bound selective execution scope required')
    support=audit.get('support_population')
    support_path=audit.get('support_population_path')
    _require(isinstance(support,dict) and digest(support)==audit.get('support_population_sha256') and
             isinstance(support_path,str) and audit.get('evidence_hashes',{}).get(support_path)==old_binding['input_hashes'].get('rotational_support.json'), 'Support population/input artifact binding missing')
    evidence=audit.get('evidence_hashes')
    _require(isinstance(evidence,dict) and evidence, 'Admission evidence missing')
    for path,expected in evidence.items():
        _require(v2._sha(expected) and verify_artifact(path,expected) is True,'Admission evidence changed')
    for diagnosis in attribution['criteria']:
        for path,expected in diagnosis['evidence_hashes'].items():
            _require(verify_artifact(path,expected) is True,'Attribution evidence changed')
    core={k:copy.deepcopy(v) for k,v in base.items() if k!='plan_sha256'}
    core.update(schema=SCHEMA,proposal_only=False,execution_authorized=True,
                final_score_approval_allowed=False,feedback_release_allowed=False,
                disputed_resolved_criteria=[],admission_audit=copy.deepcopy(audit),
                admission_audit_sha256=digest(audit),scope_receipt=copy.deepcopy(scope_receipt),
                scope_receipt_sha256=digest(scope_receipt))
    return dict(core,plan_sha256=digest(core))


def _plan(plan):
    _clean(plan)
    _require(isinstance(plan,dict) and plan.get('schema')==SCHEMA and
             plan.get('proposal_only') is False and plan.get('execution_authorized') is True and
             plan.get('final_score_approval_allowed') is False and plan.get('feedback_release_allowed') is False and
             plan.get('disputed_resolved_criteria')==[] and plan.get('selected_criteria')==['FR-02'] and
             plan.get('producer_methods')==['bearing_support'],'Invalid unresolved bearing-support scope')
    _require(plan.get('plan_sha256')==digest({k:v for k,v in plan.items() if k!='plan_sha256'}),'Selective plan changed')


def validate_plan(plan,prior,profile,verify_artifact):
    _plan(plan)
    expected=select_plan(prior,profile,plan['attribution'],plan['old_binding'],plan['new_binding'],
                        plan['admission_audit'],plan['scope_receipt'],verify_artifact,plan['selected_criteria'])
    _require(expected==plan,'Selective unresolved bearing-support plan semantics changed')
    return plan


def select_jobs(plan, compiled_jobs, prior_jobs):
    """Choose jobs once in canonical compiled order; preserve every other row.

    compiled_jobs is a list, prior_jobs an engineering report with results and
    expected_obligations. Caller must independently validate dependency closure,
    input/code/artifact bindings, and original compiled argument hashes. This
    function binds the supplied compiled arguments in its returned job manifest.
    """
    _plan(plan)
    _clean(compiled_jobs)
    _clean(prior_jobs)
    _require(isinstance(compiled_jobs, list) and compiled_jobs, 'Missing compiled jobs')
    ids = [j.get('id') for j in compiled_jobs if isinstance(j, dict)]
    _require(len(ids) == len(compiled_jobs) and all(isinstance(x,str) and x for x in ids) and len(set(ids)) == len(ids), 'Invalid compiled IDs')
    rows = prior_jobs.get('results', [])
    _require(prior_jobs.get('expected_obligations') == ids and isinstance(rows, list) and [r.get('id') for r in rows if isinstance(r,dict)] == ids, 'Prior job population/order differs')
    chosen, reused, bindings = [], [], {}
    for job, row in zip(compiled_jobs, rows):
        _require(isinstance(job.get('method'), str) and job.get('method') == row.get('method') and
                 isinstance(job.get('source_path'), str) and job.get('source_path') == row.get('source_path') and
                 isinstance(job.get('arguments'), dict), 'Prior compiled job identity differs')
        bindings[job['id']] = digest(job)
        (chosen if job['method'] in plan['producer_methods'] else reused).append(job['id'])
    _require(chosen and set(plan['producer_methods']) <= {j['method'] for j in compiled_jobs if j['id'] in chosen}, 'Bug producer missing from admitted jobs')
    return dict(schema=SCHEMA+'-jobs', plan_sha256=plan['plan_sha256'], selected_jobs=chosen,
                reused_jobs=reused, compiled_sha256=digest(compiled_jobs),
                compiled_job_sha256=bindings, prior_engineering_sha256=digest(prior_jobs),
                prior_result_sha256={r['id']:digest(r) for r in rows},
                dependency_validation='CALLER_REQUIRED_BEFORE_EXECUTION')


def reproduce_projection(report, profile, project, raw=None):
    """Reproduce an ordinary or selective report without changing project.

    Selective raw envelopes retain the exact old projection rows and their
    hashes. Only cause/provenance fields may differ from a fresh traversal of
    the new engineering object; every arithmetic/status/criterion binding must
    agree with unchanged project before the retained row is restored.
    """
    source=report.get('raw_evaluation',report)
    if source.get('selective_repair',{}).get('schema')==previous_v4.SCHEMA:
        return previous_v4.reproduce_projection(report,profile,project,raw)
    if source.get('selective_repair',{}).get('schema')==previous_v3.SCHEMA:
        return previous_v3.reproduce_projection(report,profile,project,raw)
    if source.get('selective_repair',{}).get('schema')==v2.SCHEMA:
        return v2.reproduce_projection(report,profile,project,raw)
    _clean(source)
    rebuilt=project(copy.deepcopy(source),copy.deepcopy(profile),copy.deepcopy(raw))
    selective=source.get('selective_repair')
    if selective is None:
        return rebuilt
    _require(isinstance(selective,dict) and selective.get('schema')==SCHEMA, 'Malformed selective provenance')
    retained=_rows(selective.get('retained_projection_rows'),profile['criteria'],exact=False)
    hashes=selective.get('retained_projection_sha256')
    expected=set(profile['criteria'])-set(selective.get('selected_criteria',[]))
    _require(set(retained)==expected and isinstance(hashes,dict) and set(hashes)==expected, 'Retained projection population differs')
    numeric=('id','weight','points','basis','fully_resolved','occurrence_credit','raw_status','raw_verdict','raw_points','original_criterion_sha256')
    for row in rebuilt['score_projection']['criteria']:
        key=row['id']
        if key in retained:
            _require(digest(retained[key])==hashes[key] and all(_same(row.get(k),retained[key].get(k)) for k in numeric), 'Retained projection binding differs '+key)
    rebuilt['score_projection']['criteria']=[copy.deepcopy(retained.get(r['id'],r)) for r in rebuilt['score_projection']['criteria']]
    return rebuilt


def merge_bound_units(old,new,weight,old_engineering,new_engineering,plan):
    """Bind changed producer evidence separately from the unchanged population.

    The original certificate source hash includes the producing job. Requiring
    equality after rerunning that job is incorrect. Verify both hashes against
    their exact jobs, preserve every decided old unit, then hash the composite.
    """
    _require(old.get('id')==new.get('id')=='FR-02','Only FR-02 occurrence transitions admitted')
    _clean(old_engineering);_clean(new_engineering)
    support=plan['admission_audit'].get('support_population')
    _require(isinstance(support,dict) and digest(support)==plan['admission_audit'].get('support_population_sha256'),'Unbound support population')
    expected=[r['instance'] for r in support['rotating']]
    def producer(engineering):
        rows=engineering.get('results',[])
        matches=[r for r in rows if r.get('id')=='bearing_support']
        _require(len(matches)==1 and matches[0].get('method')=='bearing_support' and matches[0].get('source_path')=='rotational_support.json','Wrong or duplicate producer')
        return matches[0]
    left_job,right_job=producer(old_engineering),producer(new_engineering)
    a,b=_occurrence(old,weight),_occurrence(new,weight)
    _require(a['expected_instances']==b['expected_instances']==expected and a['population']==b['population'],'Occurrence population changed')
    _require(a['source_sha256']==digest(dict(population=support,bearing=left_job)),'Original occurrence producer binding differs')
    _require(b['source_sha256']==digest(dict(population=support,bearing=right_job)),'Candidate occurrence producer binding differs')
    _require(plan['old_binding']['input_hashes']==plan['new_binding']['input_hashes'],'Input binding differs')
    merged=copy.deepcopy(new);units=[];retained=[];origins={}
    for left,right in zip(a['units'],b['units']):
        keep=left['verdict'] in ('YES','NO')
        if keep:
            _require(right['verdict']==left['verdict'],'Candidate contradicts a decided occurrence')
            retained.append(left['instance'])
        chosen=left if keep else right;units.append(copy.deepcopy(chosen))
        origins[left['instance']]=dict(origin='RETAINED' if keep else 'SELECTIVE',unit_sha256=digest(chosen),
            producer_sha256=digest(left_job if keep else right_job))
    provenance=dict(schema='selective-fr-occurrence-producer-transition182-v1',population_sha256=digest(support),
        old_certificate_source_sha256=a['source_sha256'],new_certificate_source_sha256=b['source_sha256'],
        old_producer_sha256=digest(left_job),new_producer_sha256=digest(right_job),unit_origins=origins,
        old_binding=copy.deepcopy(plan['old_binding']),new_binding=copy.deepcopy(plan['new_binding']))
    merged['selective_occurrence_provenance']=provenance
    p=merged['partial_credit'];p['units']=units;p['source_sha256']=digest(provenance)
    n=len(units);yes=sum(u['verdict']=='YES' for u in units);no=sum(u['verdict']=='NO' for u in units);unknown=n-yes-no
    bounds=[weight*yes/n,weight*(yes+unknown)/n]
    p.update(total=n,passed=yes,failed=no,unresolved=unknown,points=None if unknown else bounds[0],points_bounds=bounds)
    merged.update(points=p['points'],points_bounds=copy.deepcopy(bounds),score_status='UNRESOLVED' if unknown else 'DECIDED')
    _occurrence(merged,weight)
    _require(not no or merged.get('verdict')!='YES','Full pass contradicts failed occurrence')
    return merged,retained


def merge_reports(plan, prior_report, candidate_report, profile, project, prior_raw=None, candidate_raw=None, verify_artifact=None):
    """Return (provisional_report, audit) using unchanged project(report,profile,raw).

    candidate_report is the unprojected new-version envelope; criteria may be
    selected-only or all17. Nonselected candidate rows are ignored, not credited.
    prior_raw/candidate_raw are separately bound engineering evidence objects.
    The caller must validate actual new producer results, physical guards,
    sourcing certificates and artifact hashes before invoking this pure merge.
    The merged raw envelope conservatively remains EVALUATOR_ERROR with null
    total; its explicit RSS projection supplies the fixed-denominator score.
    No full-engine rerun or whole-engine completeness is implied by the merge.
    """
    _plan(plan)
    _require(digest(prior_report)==plan['prior_report_sha256'] and digest(profile)==plan['profile_sha256'], 'Prior report/profile changed')
    validate_plan(plan,prior_report,profile,verify_artifact)
    old,projection=_projected(prior_report,profile)
    _clean(candidate_report)
    _clean(prior_raw)
    _clean(candidate_raw)
    _require(isinstance(candidate_report,dict) and 'score_projection' not in candidate_report, 'Candidate must be raw criterion envelope')
    _require(_same(candidate_report.get('release'),plan['new_binding']['release']) and
             candidate_report.get('input_hashes')==plan['new_binding']['input_hashes'], 'Candidate source/input binding differs')
    candidates=_rows(candidate_report.get('criteria'),profile['criteria'],exact=False)
    _require(set(plan['selected_criteria']) <= set(candidates), 'Selected candidate criterion missing')
    rebuilt=reproduce_projection(prior_report,profile,project,prior_raw)
    _projection_equal(prior_report,rebuilt)
    merged_rows=[]; origins={}; retained_units={}
    for key,rule in profile['criteria'].items():
        if key not in plan['selected_criteria']:
            row=copy.deepcopy(old[key]); origin='RETAINED'
        else:
            row,retained=merge_bound_units(old[key],candidates[key],rule['weight'],prior_raw,candidate_raw,plan);origin='SELECTIVE_INVALIDATED_CLAIM' if key in plan['disputed_resolved_criteria'] else 'SELECTIVE_UNRESOLVED_CLAIM'
            if key=='SRC-01':retained=_sourcing_units(old[key],row,rule['weight'],plan['new_binding']['input_hashes'])
            retained_units[key]=retained
        merged_rows.append(row)
        origins[key]=dict(origin=origin,old_criterion_sha256=digest(old[key]),
                          accepted_criterion_sha256=digest(row),
                          candidate_criterion_sha256=digest(candidates[key]) if key in plan['selected_criteria'] else None,
                          old_package_sha256=prior_report.get('raw_evaluation',{}).get('selective_repair',{}).get('criterion_origins',{}).get(key,{}).get('accepted_package_sha256',plan['old_binding']['package_sha256']),
                          accepted_package_sha256=plan['new_binding']['package_sha256'] if origin!='RETAINED' else prior_report.get('raw_evaluation',{}).get('selective_repair',{}).get('criterion_origins',{}).get(key,{}).get('accepted_package_sha256',plan['old_binding']['package_sha256']))
    raw=dict(status='EVALUATOR_ERROR',score=None,feasible=False if any(r.get('status')=='DECIDED' and r.get('verdict')=='NO' for r in merged_rows) else None,
             criteria=merged_rows,coverage={'selective_criterion_merge':True,'full_engine_rerun':False},
             release=copy.deepcopy(plan['new_binding']['release']),input_hashes=copy.deepcopy(plan['new_binding']['input_hashes']),
             elapsed_seconds=candidate_report.get('elapsed_seconds',0),paid_calls=copy.deepcopy(candidate_report.get('paid_calls')),
             selective_repair=dict(schema=SCHEMA,plan_sha256=plan['plan_sha256'],
                 prior_report_sha256=digest(prior_report),candidate_report_sha256=digest(candidate_report),
                 prior_engineering_sha256=digest(prior_raw),candidate_engineering_sha256=digest(candidate_raw),
                 old_binding=copy.deepcopy(plan['old_binding']),new_binding=copy.deepcopy(plan['new_binding']),
                 selected_criteria=copy.deepcopy(plan['selected_criteria']),criterion_origins=origins,
                 retained_projection_rows=[copy.deepcopy(projection[k]) for k in plan['retained_criteria']],
                 retained_projection_sha256={k:digest(projection[k]) for k in plan['retained_criteria']},
                 retained_decided_units=retained_units,
                 disputed_resolved_criteria=copy.deepcopy(plan['disputed_resolved_criteria']),
                 admission_audit_sha256=plan['admission_audit_sha256'],scope_receipt_sha256=plan['scope_receipt_sha256'],
                 scope='Provisional criterion-level composite; all valid original evidence retained under its version; root review required.'))
    result=reproduce_projection(raw,profile,project,candidate_raw)
    accepted,projected=_projected(result,profile)
    for key in plan['retained_criteria']:
        _require(_same(accepted[key],old[key]), 'Retained criterion changed '+key)
        # Fully resolved policy-zero causes may mention old engineering hashes;
        # old evidence is intentionally authoritative. Never overwrite these
        # projection rows with a new worker's cause traversal.
        numeric=('id','weight','points','basis','fully_resolved','occurrence_credit','raw_status','raw_verdict','raw_points','original_criterion_sha256')
        _require(all(_same(projected[key].get(k),projection[key].get(k)) for k in numeric), 'Retained contribution changed '+key)
    result['score_projection']['criteria']=[copy.deepcopy(projection[r['id']]) if r['id'] in plan['retained_criteria'] else r for r in result['score_projection']['criteria']]
    # Partial known-unit merging may change a target projection, but can never
    # silently lose verified prior occurrence credit.
    for key in plan['selected_criteria']:
        if old[key].get('partial_credit') is not None:
            _require(projected[key]['points']+1e-12>=projection[key]['points'], 'Verified occurrence credit lost')
    result.update(review_status='PROVISIONAL_UNRESOLVED' if result['score_projection']['unresolved_criteria'] else 'PROVISIONAL_AWAITING_ROOT_REVIEW',
                  status='PROVISIONAL_UNRESOLVED' if result['score_projection']['unresolved_criteria'] else 'PROVISIONAL_AWAITING_ROOT_REVIEW',
                  provisional_score=result['score'],accepted_final_score=None,final_score_approval_allowed=False,feedback_release_allowed=False,
                  audit_complete=False,personal_inspection_complete=False,diagnosis_complete=False,final_review_approved=False)
    audit=dict(schema=SCHEMA+'-audit',status='PASS_PROTOCOL_ONLY',plan_sha256=plan['plan_sha256'],
               prior_report_sha256=digest(prior_report),candidate_report_sha256=digest(candidate_report),
               provisional_report_sha256=digest(result),merged_projection_input_sha256=digest(raw),
               selected_criteria=copy.deepcopy(plan['selected_criteria']),retained_criteria=copy.deepcopy(plan['retained_criteria']),
               retained_decided_units=retained_units,criterion_origins=origins,
               provisional_score=result['score'],accepted_final_score=None,feedback_release_allowed=False,final_score_approval_allowed=False,
               review_status=result['review_status'],maximum_points=100,normalization='none',
               unresolved_criteria=copy.deepcopy(result['score_projection']['unresolved_criteria']),
               notes=['No CAD or source evidence is validated by this pure protocol.',
                      'Actual producer, artifact, dependency and protected-guard validation is the caller responsibility.',
                      'Personal all17 review remains required; this is not feedback approval.'])
    return result,audit
