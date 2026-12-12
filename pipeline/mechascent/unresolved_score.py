"""Decision152 reported score; preserve raw engineering results and error causes."""
import copy,math
from .files import digest
from .attempt_outcomes import IntegrityFailure,protected
POLICY='unresolved-criterion-zero190-v1'

def finite(value):
    return type(value) in (int,float) and math.isfinite(value)

def project(report,profile):
    if protected(report):raise IntegrityFailure('Protected failure cannot be scored by unresolved-zero policy')
    rules=profile['criteria'];maximum=profile['maximum_points']
    if len(rules)!=17 or maximum!=100 or not math.isclose(sum(r['weight'] for r in rules.values()),100):
        raise IntegrityFailure('Score profile changed')
    ids=[r['id'] for r in report['criteria']]
    if len(ids)!=len(set(ids)) or set(ids)-set(rules):raise IntegrityFailure('Invalid criterion population')
    byid={r['id']:r for r in report['criteria']};rows=[]
    for key,rule in rules.items():
        c=byid.get(key);weight=rule['weight'];value=c.get('points') if c else None
        resolved=bool(c and c.get('status')=='DECIDED' and c.get('verdict') in ('YES','NO')
            and c.get('score_status')!='UNRESOLVED' and not c.get('partial_credit',{}).get('unresolved',0))
        if resolved and value is None and not rule.get('score_rule') and not key.startswith('SO-'):
            value=weight if c['verdict']=='YES' else 0.
        if resolved and not finite(value):resolved=False
        if resolved and not 0<=value<=weight:raise IntegrityFailure('Resolved contribution outside fixed weight: '+key)
        rejected=report.get('status')=='REJECTED_INPUT'
        reason=('Submission rejected; see original admission reasons' if rejected else
                None if resolved else 'Criterion has no resolved contribution; zero for reported scoring only. Original error/evidence follows.')
        rows.append(dict(id=key,weight=weight,points=0. if rejected or not resolved else float(value),
            basis='SUBMISSION_REJECTION_ZERO' if rejected else 'RESOLVED_CONTRIBUTION' if resolved else 'UNRESOLVED_CRITERION_POLICY_ZERO',
            evaluation_status=c.get('status') if c else 'NOT_EVALUATED',evaluation_verdict=c.get('verdict') if c else None,
            raw_points=c.get('points') if c else None,reason=reason,criterion_sha256=digest(c) if c else None,
            original_evidence=copy.deepcopy(c.get('evidence')) if c else None,
            attempt_failure=copy.deepcopy(report.get('attempt_failure')) if not resolved else None))
    result=copy.deepcopy(report)
    original=copy.deepcopy(report);original.pop('diagnostics',None)
    score=sum(r['points'] for r in rows)
    projection=dict(id=POLICY,score=score,maximum_points=maximum,normalization='none',
        unresolved_criteria=[r['id'] for r in rows if r['basis']=='UNRESOLVED_CRITERION_POLICY_ZERO'],criteria=rows,
        raw_score=report.get('score'),raw_report_sha256=digest(report),raw_status=report['status'],
        evaluation_complete=report.get('status')=='COMPLETE',physical_measurements_invented=False)
    result.update(score=score,score_projection=projection,raw_evaluation=original)
    # Never reinterpret an evaluator failure as a successful/measured evaluation.
    return result

def rankable(record):
    p=record.get('score_projection',{})
    return (record.get('submitted',True) and p.get('id')==POLICY and finite(record.get('score'))
        and record['score']==p.get('score') and len(p.get('criteria',[]))==17
        and math.isclose(record['score'],sum(r['points'] for r in p['criteria']))
        and not protected(record))
