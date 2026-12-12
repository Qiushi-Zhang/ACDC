"""RSS-pre-exp: verified credit survives ordinary failures; no invented measurements.

Only evaluator-owned bound rows are accepted by the controller. Submission
attribution follows typed rule-violation receipts, never exception wording.
"""
import copy,math
from .files import digest
from .attempt_outcomes import IntegrityFailure,protected
POLICY='rss-pre-exp-verified-credit-v1'
CATEGORIES={'SUBMISSION_ERROR':'DESIGNER_SUBMISSION_VIOLATION',
 'SUBMISSION_NAMING_ERROR':'DESIGNER_SUBMISSION_VIOLATION',
 'PIPELINE_GAP':'EVALUATOR_CAPABILITY_GAP','EXECUTION_ERROR':'CHECKER_PROCESSING_FAILURE'}
VIRTUAL={'mount:base':'external_mounting','mount:output':'external_mounting','stationary':'bearing_support','output_motion':'transmission','functional_stages':'transmission'}

def finite(v):return type(v) in (int,float) and math.isfinite(v)
def safe(value):
    if isinstance(value,float) and not math.isfinite(value):return {'invalid_number':repr(value)}
    if isinstance(value,dict):return {str(k):safe(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [safe(v) for v in value]
    if value is None or type(value) in (str,int,float,bool):return value
    return {'invalid_type':type(value).__name__}
def sha(value):return digest(safe(value))
def preview(value):
    if isinstance(value,dict):return {k:preview(v) for k,v in value.items() if k not in ('normalized_constraint_matrix','null_basis','body_twists','equalities','unilateral_rows')}
    if isinstance(value,list):return [preview(v) for v in value[:12]]+([{'preview_truncated':True,'total':len(value)}] if len(value)>12 else [])
    if isinstance(value,str) and len(value)>2000:return value[:2000]+' [preview truncated; see evidence pointer]'
    return safe(value)
def receipts(value,pointer):
    found=[]
    if isinstance(value,dict):
        category=value.get('category');kind=CATEGORIES.get(category) if isinstance(category,str) else None
        if kind or value.get('error') or value.get('error_type') or value.get('finalization_error') or value.get('scoring_error'):
            found.append(dict(attribution=kind or 'CHECKER_PROCESSING_FAILURE',pointer=pointer,
                category=category,reason=value.get('reason') or value.get('error') or value.get('scoring_error') or value.get('error_type') or 'See original typed receipt',evidence_preview=preview(value),evidence_sha256=sha(value)))
        for k,v in value.items():
            if k in ('normalized_constraint_matrix','null_basis','body_twists'):continue
            if isinstance(v,(dict,list)):found.extend(receipts(v,pointer+'/'+str(k)))
    elif isinstance(value,list):
        for i,v in enumerate(value):found.extend(receipts(v,pointer+'/'+str(i)))
    return found

def occurrence_credit(c,weight):
    p=c.get('partial_credit');key=c['id']
    if key not in ('FR-02','MF-01') or not isinstance(p,dict):raise ValueError('No supported occurrence certificate')
    units=p.get('units');expected=p.get('expected_instances');binding=p.get('source_sha256','')
    if not isinstance(units,list) or not isinstance(expected,list):raise ValueError('Missing occurrence population')
    if p.get('rule')!='occurrence-functional-credit-v1' or p.get('population')!=({'FR-02':'rotating_components','MF-01':'custom_printed_occurrences'}[key]):raise ValueError('Unknown occurrence rule')
    if not isinstance(binding,str) or len(binding)!=64 or any(x not in '0123456789abcdef' for x in binding):raise ValueError('Missing occurrence source binding')
    names=[];yes=no=unknown=0
    for u in units:
        if not isinstance(u,dict) or not isinstance(u.get('instance'),str) or not u['instance'] or u.get('verdict') not in ('YES','NO',None) or not isinstance(u.get('evidence'),dict) or not u['evidence']:raise ValueError('Malformed occurrence receipt')
        names.append(u['instance']);yes+=u.get('verdict')=='YES';no+=u.get('verdict')=='NO';unknown+=u.get('verdict') is None
    n=len(names)
    if names!=expected or len(set(names))!=n or (not n and key!='MF-01'):raise ValueError('Occurrence population differs')
    counts={'total':n,'passed':yes,'failed':no,'unresolved':unknown}
    if any(type(p.get(k)) is not int or p[k]!=v for k,v in counts.items()):raise ValueError('Occurrence counts differ')
    lo=weight*yes/n if n else weight;hi=weight*(yes+unknown)/n if n else weight
    for bounds in (p.get('points_bounds'),c.get('points_bounds')):
        if not isinstance(bounds,list) or len(bounds)!=2 or not all(finite(v) for v in bounds) or not all(math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12) for a,b in zip(bounds,[lo,hi])):raise ValueError('Occurrence bounds differ')
    expected_points=None if unknown else lo
    for value in (p.get('points'),c.get('points')):
        if expected_points is None:
            if value is not None:raise ValueError('Unresolved certificate supplies complete points')
        elif not finite(value) or not math.isclose(value,expected_points,abs_tol=1e-12):raise ValueError('Occurrence points differ')
    if c.get('score_status')!=('UNRESOLVED' if unknown else 'DECIDED'):raise ValueError('Occurrence score status differs')
    return lo,dict(**counts,expected_instances=names,verified_credit_instances=[u['instance'] for u in units if u['verdict']=='YES'],unresolved_instances=[u['instance'] for u in units if u['verdict'] is None],unresolved_weight=hi-lo,certificate_sha256=sha(p))

def causes_for(c,raw,report,key):
    found=receipts(c.get('evidence',{}),f'raw_evaluation/criteria/{key}/evidence')
    found+=receipts(c.get('partial_credit',{}),f'raw_evaluation/criteria/{key}/partial_credit')
    if c.get('policy_id')=='registered-naming-criterion-zero-v1':
        found.append(dict(attribution='DESIGNER_SUBMISSION_VIOLATION',reason='Exact published identifier violation',pointer=f'raw_evaluation/criteria/{key}/evidence',evidence=safe(c['evidence'])))
    obligations=c.get('evidence',{}).get('obligations',[]) if isinstance(c.get('evidence'),dict) else []
    if not isinstance(obligations,list):obligations=[]
    relevant={VIRTUAL.get(x,x) for x in obligations if isinstance(x,str)}
    for i,j in enumerate(raw.get('results',[]) if isinstance(raw.get('results'),list) else []):
        if isinstance(j,dict) and j.get('id') in relevant:found.extend(receipts(j,f'engineering_evidence.json#/results/{i}'))
    if report.get('status')=='REJECTED_INPUT' and report.get('submission_rejection',{}).get('issues'):
        found.append(dict(attribution='DESIGNER_SUBMISSION_VIOLATION',reason='Deterministic admission rejection',pointer='raw_evaluation/submission_rejection',evidence=safe(report['submission_rejection'])))
    if not found:
        failure=report.get('attempt_failure') or report.get('failure')
        found.append(dict(attribution='ATTEMPT_PROCESSING_FAILURE' if failure else 'UNKNOWN_CAUSE',reason='No more specific bound cause is available; do not infer designer noncompliance',evidence=safe(failure or c.get('evidence') or {})))
    return found

def project(report,profile,raw=None):
    raw=raw if isinstance(raw,dict) else {};original=copy.deepcopy(report)
    if not isinstance(report,dict):report={}
    if protected(report) or protected(report.get('finalization_error')):raise IntegrityFailure('Protected failure cannot be policy-scored')
    rules=profile['criteria']
    if len(rules)!=17 or profile['maximum_points']!=100 or not math.isclose(sum(r['weight'] for r in rules.values()),100):raise IntegrityFailure('Fixed score profile changed')
    rows=report.get('criteria',[]);rows=rows if isinstance(rows,list) else []
    valid={};invalid=[]
    for index,c in enumerate(rows):
        if not isinstance(c,dict) or not isinstance(c.get('id'),str) or c.get('id') not in rules:
            invalid.append(dict(pointer=f'raw_evaluation/criteria/{index}',reason='Malformed or unexpected criterion row',evidence=safe(c)));continue
        valid.setdefault(c['id'],[]).append(c)
    out=[]
    for key,rule in rules.items():
        group=valid.get(key,[]);c=group[0] if len(group)==1 else {};weight=rule['weight'];points=0.;units=None;error=None;resolved=False
        try:
            if len(group)!=1:raise ValueError('Missing criterion' if not group else 'Duplicate criterion rows')
            if c.get('partial_credit') is not None:
                points,units=occurrence_credit(c,weight);resolved=units['unresolved']==0
            else:
                value=c.get('points')
                resolved=(c.get('status')=='DECIDED' and c.get('verdict') in ('YES','NO') and c.get('score_status')!='UNRESOLVED')
                if resolved and value is None and not rule.get('score_rule') and not key.startswith('SO-'):value=weight if c['verdict']=='YES' else 0.
                if not resolved:raise ValueError('Criterion has no complete verified contribution')
                if not finite(value) or not 0<=value<=weight:raise ValueError('Missing, nonfinite or out-of-range verified points')
                if not rule.get('score_rule') and not key.startswith('SO-'):
                    expected=weight if c['verdict']=='YES' else 0.
                    if not math.isclose(value,expected,rel_tol=1e-12,abs_tol=1e-12):raise ValueError('Binary criterion points contradict its verdict')
                points=float(value)
        except (TypeError,ValueError,KeyError) as exc:
            points=0.;resolved=False;error=str(exc)
        # Admission rejection cannot erase independently validated results; normally
        # admission runs before measurement, so its missing rows still contribute0.
        try:cause=causes_for(c,raw,report,key) if not resolved or c.get('policy_id') else []
        except (TypeError,ValueError,KeyError,AttributeError) as exc:cause=[dict(attribution='UNKNOWN_CAUSE',reason='Cause receipt malformed; no designer fault inferred',error_type=type(exc).__name__)]
        if error:cause.append(dict(attribution='SCORING_EVIDENCE_GAP',reason=error,pointer=f'raw_evaluation/criteria/{key}'))
        basis='VERIFIED_OCCURRENCE_CREDIT_WITH_UNRESOLVED_ZERO' if units and not resolved else 'VERIFIED_CONTRIBUTION' if resolved else 'UNRESOLVED_CONTRIBUTION_ZERO'
        out.append(dict(id=key,weight=weight,points=points,basis=basis,fully_resolved=resolved,occurrence_credit=units,raw_status=c.get('status','NOT_EVALUATED'),raw_verdict=c.get('verdict'),raw_points=safe(c.get('points')),causes=cause,original_criterion_sha256=sha(c) if c else None,physical_measurement_invented=False))
    result=copy.deepcopy(report);result.setdefault('status','EVALUATOR_ERROR');result.setdefault('feasible',None)
    for key,default in [('coverage',{}),('release',{}),('elapsed_seconds',0),('paid_calls',None)]:result.setdefault(key,default)
    result['criteria']=rows;result['raw_evaluation']=safe(original)
    total=math.fsum(r['points'] for r in out)
    result['score']=total;result['score_projection']=dict(id=POLICY,score=total,maximum_points=100,normalization='none',criteria=out,unresolved_criteria=[r['id'] for r in out if not r['fully_resolved']],raw_status=report.get('status'),raw_score=safe(report.get('score')),raw_report_sha256=sha(original),scoring_errors=invalid,physical_measurements_invented=False,evaluation_complete=report.get('status')=='COMPLETE' and all(r['fully_resolved'] for r in out))
    return safe(result)

def rankable(record):
    p=record.get('score_projection',{})
    return (record.get('submitted',True) and p.get('id')==POLICY and finite(record.get('score')) and record.get('score')==p.get('score') and len(p.get('criteria',[]))==17 and math.isclose(record['score'],sum(r['points'] for r in p['criteria'])) and not protected(record))

def feedback(report,raw=None):
    raw=raw if isinstance(raw,dict) else {};p=report['score_projection'];original=report.get('raw_evaluation',{})
    errors=receipts(raw,'engineering_evidence.json#')+receipts(original,'evaluation.json#/raw_evaluation')
    errors+=copy.deepcopy(p.get('scoring_errors',[]))
    errors+=copy.deepcopy(report.get('reporting_errors',[]))
    if isinstance(raw.get('results'),list):
        for i,j in enumerate(raw['results']):
            if isinstance(j,dict) and j.get('status')!='DECIDED' and not receipts(j,''):
                errors.append(dict(pointer=f'engineering_evidence.json#/results/{i}',attribution='UNRESOLVED_CHECK',reason=j.get('reason') or 'No completed checking result',evidence=safe(j)))
    entries=[]
    for r in p['criteria']:
        entries.append(dict(criterion=r['id'],status=r['raw_status'],verdict=r['raw_verdict'],points=r['points'],outcome_kind=r['basis'],facts=['Verified credit is preserved; only unsupported credit contributes0. Raw feasibility and physical verdict remain separate.'],evidence_links=[dict(pointer='evaluation.json#/score_projection/criteria/'+str(len(entries)))],unresolved_cause=copy.deepcopy(r['causes']),partial_credit=copy.deepcopy(r['occurrence_credit']),reported_score_basis=r['basis']))
    original_rows=report.get('criteria',[])
    for row in entries:
        matches=[c for c in original_rows if isinstance(c,dict) and c.get('id')==row['criterion']]
        if len(matches)!=1 or not isinstance(matches[0].get('partial_credit'),dict):continue
        units=matches[0]['partial_credit'].get('units',[])
        if not isinstance(units,list):continue
        row['failed_occurrences']=[dict(instance=u.get('instance'),verdict=u.get('verdict'),facts=preview(u.get('evidence',{})),
            evidence_pointer=f'evaluation.json#/raw_evaluation/criteria/{original_rows.index(matches[0])}/partial_credit/units/{i}',attributed_causes=receipts(u.get('evidence',{}),'occurrence/'+str(u.get('instance')))) for i,u in enumerate(units) if isinstance(u,dict) and u.get('verdict')!='YES']
    guidance=('Use every prior own-run error and unresolved receipt to improve the next design. Correct demonstrated submission-rule violations using the exact published identifiers, required records and evidence. Where a checker reports an unsupported operation, choose a compliant, fully documented design or representation that avoids that issue when possible. For processing failures, inspect the reported cause and seek a compliant way to avoid recurrence; do not assume the design caused an evaluator defect. Do not omit required evidence, invent measurements, weaken requirements or exploit the checker. No suggested change guarantees a pass.')
    try:engineering_sha=digest(raw) if raw else None
    except (ValueError,TypeError):
        engineering_sha=None;errors.append(dict(attribution='CHECKER_PROCESSING_FAILURE',reason='Full engineering evidence has invalid JSON numeric values; original file preserved'))
    return dict(schema='rss-pre-exp-feedback-v1',score=report['score'],feasible=report.get('feasible'),score_policy=POLICY,unresolved_criteria=p['unresolved_criteria'],engineering_sha256=engineering_sha,criteria=entries,checking_errors=errors,submission_rejection=copy.deepcopy(report.get('submission_rejection')),attempt_failure=copy.deepcopy(report.get('attempt_failure') or report.get('failure')),interpretation='Reported points preserve verified results. Remaining unsupported credit is0 by policy; errors are not claimed as physical failures. Attribution requires typed evaluator evidence.',checks_to_revisit=guidance,revision_guidance=guidance)


def recover(report,raw,profile,inputs,release):
    """Recover independent valid rows from the current bound checkpoint only."""
    if not isinstance(raw,dict):return report,[dict(attribution='CHECKER_PROCESSING_FAILURE',reason='Checkpoint is not an object')]
    if protected(raw) or protected(raw.get('finalization_error')):raise IntegrityFailure('Protected checkpoint failure cannot be policy-scored')
    binding=raw.get('binding')
    if not isinstance(binding,dict) or not {'inputs','release'}<=set(binding):
        return report,[dict(attribution='SCORING_EVIDENCE_GAP',reason='Checkpoint lacks source/input binding; no checkpoint credit used')]
    if binding['inputs']!=inputs or binding['release']!=release:raise IntegrityFailure('Saved checkpoint source/input binding changed')
    b=raw.get('benchmark_report',{});candidate=b.get('criteria',[]) if isinstance(b,dict) else []
    if not isinstance(candidate,list):return report,[dict(attribution='SCORING_EVIDENCE_GAP',reason='Checkpoint criterion list malformed')]
    current=project(report,profile)['score_projection']['criteria']
    trial=copy.deepcopy(report);trial['criteria']=candidate
    alternative=project(trial,profile)['score_projection']['criteria']
    rows=copy.deepcopy(report.get('criteria',[]));rows=rows if isinstance(rows,list) else [];used=[]
    for a,c in zip(current,alternative):
        if not a['fully_resolved'] and not a['occurrence_credit'] and (c['fully_resolved'] or c['occurrence_credit']):
            key=a['id'];matches=[r for r in candidate if isinstance(r,dict) and r.get('id')==key]
            if len(matches)!=1:continue
            rows=[r for r in rows if not isinstance(r,dict) or r.get('id')!=key]+copy.deepcopy(matches);used.append(key)
    if not used:return report,[]
    result=copy.deepcopy(report);result['before_checkpoint_recovery']=safe(report);result['criteria']=rows
    result['checkpoint_recovery']=dict(criteria=used,checkpoint_sha256=sha(raw),inputs_sha256=sha(inputs),source=copy.deepcopy(release),selection='Only missing/invalid unresolved contributions; valid current contributions preserved')
    return result,[]
