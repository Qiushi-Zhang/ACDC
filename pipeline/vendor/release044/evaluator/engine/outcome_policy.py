"""Explicit score projection; original evaluation certificates are not rewritten.

User-authorized policy: invalid submissions score zero overall. Unevaluated
criteria score zero with a reason. For existing occurrence-based criteria,
verified passing occurrences retain credit and unevaluated occurrences earn
zero. Numeric completion is distinct from evaluation completion and feasibility.
"""
import copy,hashlib,json,math

POLICY='explicit-unverified-zero-v1'
INVALID={'REJECTED_INPUT','INVALID_INCOMPLETE','INVALID_SUBMISSION'}

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def number(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def project(raw,report,profile,validate_partial):
    rules=profile['criteria'];maximum=profile['maximum_points']
    if not number(maximum) or not math.isclose(sum(r['weight'] for r in rules.values()),maximum,abs_tol=1e-8):raise ValueError('Invalid scoring profile')
    original=report.get('criteria',[]);ids=[r['id'] for r in original]
    if len(ids)!=len(set(ids)) or set(ids)-set(rules):raise ValueError('Duplicate or unexpected criterion')
    by_id={r['id']:r for r in original};invalid=raw.get('status') in INVALID or report.get('status') in INVALID
    rows=[];unverified=[]
    for key,rule in rules.items():
        row=by_id.get(key);weight=rule['weight'];value=0.;reason=None;basis='VERIFIED_RESULT';resolved=False
        if not number(weight) or weight<0:raise ValueError('Invalid criterion weight')
        if invalid:
            reason='Submission rejected before an admissible complete evaluation: '+json.dumps(raw.get('issues',raw.get('reason',report.get('reason','Required submission was not completed'))),ensure_ascii=False)
            basis='POLICY_ZERO_INVALID_SUBMISSION'
        elif row is None:
            reason='Evaluator returned no criterion certificate';basis='POLICY_ZERO_NOT_EVALUATED'
        else:
            resolved=row.get('status')=='DECIDED' and row.get('verdict') in ('YES','NO') and bool(row.get('evidence'))
            if rule.get('score_rule'):
                try:
                    strict=validate_partial(row)
                    c=row['partial_credit'];n=c['total']
                    value=weight*c['passed']/n if n else weight
                    if strict is None:
                        basis='VERIFIED_PARTIAL_WITH_UNEVALUATED_UNITS_ZERO'
                        reason=f"{c['unresolved']} of {n} occurrences lack a complete certificate and earn zero by policy; verified passing occurrences retain credit"
                        resolved=False
                    elif not math.isclose(value,strict,abs_tol=1e-8):raise ValueError('Partial weight disagrees with profile')
                except (ValueError,KeyError,TypeError) as exc:
                    value=0.;resolved=False;basis='POLICY_ZERO_INVALID_CERTIFICATE';reason=str(exc)
            elif resolved and key.startswith('SO-'):
                value=row.get('points')
                if not number(value) or not 0<=value<=weight:
                    value=0.;resolved=False;basis='POLICY_ZERO_INVALID_CERTIFICATE';reason='Missing, nonfinite or out-of-range objective contribution'
            elif resolved:value=weight if row['verdict']=='YES' else 0.
            else:
                basis='POLICY_ZERO_NOT_EVALUATED'
                reason='No complete criterion certificate: '+json.dumps(row.get('evidence',{'status':row.get('status')}),ensure_ascii=False)
            if row.get('decision_basis')=='BENCHMARK_POLICY' and row.get('policy_id')=='registered-naming-criterion-zero-v1':
                if value!=0 or row.get('physical_verdict') is not None or not row.get('evidence',{}).get('naming_errors'):
                    raise ValueError('Invalid naming-policy certificate')
                basis='POLICY_ZERO_SUBMISSION_NAMING';reason=row['zero_reason']
            elif row.get('decision_basis')=='BENCHMARK_POLICY':
                if key!='HC-05' or value!=0 or row.get('physical_strength_verdict') is not None:raise ValueError('Invalid inherited assembly-failure policy')
                if row.get('policy_id')=='unevaluable-fem-zero-v1':
                    basis='POLICY_ZERO_FEM_UNEVALUABLE';reason=row['strength_report']['reason']
                else:
                    basis='POLICY_ZERO_ASSEMBLY_FAILURE';reason='Verified assembly failure; FEM was not run and physical strength is unmeasured'
            elif key=='HC-05' and row.get('verdict')=='NO' and row.get('strength_report'):
                reason=row['strength_report']['reason']
        if not number(value) or not 0<=value<=weight:raise ValueError('Invalid projected contribution')
        if not resolved:unverified.append(key)
        item=dict(id=key,weight=weight,points=float(value),basis=basis,zero_or_partial_reason=reason,
            evaluation_status=row.get('status') if row else 'NOT_EVALUATED',
            evaluation_verdict=row.get('verdict') if row else None,
            evidence_sha256=digest(row) if row else None)
        if key=='HC-05':
            item['physical_strength_verdict']=row.get('verdict') if row and resolved and basis=='VERIFIED_RESULT' else None
            item['fem_execution']=row.get('fem_execution') if row else 'NOT_EVALUATED'
            item['strength_report']=copy.deepcopy(row.get('strength_report')) if row else None
        rows.append(item)
    jobs=raw.get('results',[]);jobids=[r['id'] for r in jobs]
    coverage=raw.get('complete_coverage') is True and bool(jobids) and len(jobids)==len(set(jobids)) and jobids==raw.get('expected_obligations')==raw.get('checked_obligations')
    errored=[r['id'] for r in jobs if r.get('status')!='DECIDED' or r.get('verdict') not in ('YES','NO')]
    complete=not invalid and not unverified and coverage and not errored
    total=sum(r['points'] for r in rows)
    # Preserve the authoritative raw evaluation and its unknown feasibility.
    feasible=False if invalid or any(r.get('verdict')=='NO' for r in original) else True if complete else None
    return dict(schema=POLICY,status='SCORED_INVALID_SUBMISSION' if invalid else 'SCORED_VERIFIED' if complete else 'SCORED_WITH_POLICY_ZEROS',
        score=total,maximum_points=maximum,criteria=rows,score_complete=True,evaluation_complete=complete,
        scoped_feasible=feasible,unverified_criteria=unverified,errored_obligations=errored,
        obligation_coverage_verified=coverage,original_status=report.get('status'),raw_status=raw.get('status'),
        raw_sha256=digest(raw),report_sha256=digest(report),profile_sha256=digest(profile),
        physical_results_rewritten=False)
