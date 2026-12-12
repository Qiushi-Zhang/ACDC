"""Explicit unevaluable-FEM benchmark zero, bound to this worker's findings.

This is a scoring decision, never a measured stress or physical failure.
Submission claims and prior receipts cannot authorize a current policy result.
"""
import copy,hashlib,json
from pathlib import Path

POLICY_ID='unevaluable-fem-zero-v1'
INDEPENDENCE_POLICY='assembly-independent-fem-v1'
PREDICATE='all_component_static_strength'
REASONS={'READINESS_NOT_ESTABLISHED','RIGID_MODEL_NOT_LOAD_COMPATIBLE',
         'NUMERICAL_VALIDATION_FAILED','TIME_LIMIT_EXCEEDED'}

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()

def bindings(ctx):
    from fem_adapter import FEM_READINESS_METHODS,verify_bindings
    verify_bindings(ctx)
    c=ctx['compiled']
    if ctx.get('scope')!='benchmark' or c.get('status')!='READY' or c.get('scope')!='benchmark':
        raise ValueError('Unevaluable FEM policy requires current admitted benchmark')
    jobs=[j for j in c['jobs'] if j['method'] in FEM_READINESS_METHODS]
    rows={j['id']:ctx['job_results'].get(j['id']) for j in jobs}
    if len(rows)!=len(jobs) or any(not r or r.get('id')!=k for k,r in rows.items()):
        raise ValueError('Current FEM prerequisite identities missing/duplicated')
    return dict(input_hashes=copy.deepcopy(c['input_hashes']),code_binding=copy.deepcopy(ctx['code_binding']),
                current_worker_result_sha256={k:digest(r) for k,r in rows.items()})

def result(ctx,code,reason,details,artifacts=()):
    if code not in REASONS or not isinstance(reason,str) or not reason.strip() or not details:
        raise ValueError('Explicit supported FEM failure reason and evidence required')
    root=Path(ctx['output']).resolve();files={}
    for name in artifacts:
        p=Path(name).resolve()
        if not p.is_relative_to(root) or not p.is_file():raise ValueError('Unsafe/missing FEM failure artifact')
        files[str(p.relative_to(root))]=hashlib.sha256(p.read_bytes()).hexdigest()
    proof=dict(policy_id=POLICY_ID,independence_policy=INDEPENDENCE_POLICY,criterion='HC-05',
        score_contributions={'HC-05':0.},benchmark_decision='NO',label='FEM unevaluable—benchmark zero',
        physical_strength_verdict=None,stress_measurement=None,reason_code=code,reason=reason,
        fem_execution='NOT_RUN_READINESS_FAILURE' if code=='READINESS_NOT_ESTABLISHED' else 'ATTEMPTED_NO_VALID_COMPLETE_RESULT',
        failure_evidence=copy.deepcopy(details),artifact_root=str(root),artifact_hashes=files,**bindings(ctx))
    # Internal receipt is not part of submitted documents or reused catalog data.
    ctx['_current_fem_zero_receipt']=copy.deepcopy(proof)
    return dict(category='BENCHMARK_POLICY',verdict='NO',predicate=PREDICATE,evidence=proof)

def valid_result(ctx,job,r):
    if (job.get('method')!=PREDICATE or r.get('predicate')!=PREDICATE or
        r.get('category')!='BENCHMARK_POLICY' or r.get('verdict')!='NO'):return False
    proof=r.get('evidence');receipt=ctx.get('_current_fem_zero_receipt')
    if not proof or proof!=receipt or proof.get('policy_id')!=POLICY_ID:return False
    try:
        if any(proof.get(k)!=v for k,v in bindings(ctx).items()):return False
        root=Path(proof['artifact_root']).resolve()
        allowed={Path(ctx['output']).resolve()}
        if ctx.get('_bound_prior_fem_artifact_root'):allowed.add(Path(ctx['_bound_prior_fem_artifact_root']).resolve())
        if root not in allowed:return False
        for name,h in proof['artifact_hashes'].items():
            p=(root/name).resolve()
            if not p.is_relative_to(root) or hashlib.sha256(p.read_bytes()).hexdigest()!=h:return False
    except (ValueError,KeyError,OSError):return False
    return True

def report(strength):
    """Portable score explanation; retained with criterion and score projection."""
    from registry import CRITERIA
    e=strength['evidence']
    if strength.get('decision_basis')=='BENCHMARK_POLICY' and e.get('policy_id')==POLICY_ID:
        return dict(policy_id=POLICY_ID,label=e['label'],reason_code=e['reason_code'],reason=e['reason'],
            points=0.,stress_measurement=None,physical_strength_verdict=None,fem_execution=e['fem_execution'],
            failure_evidence=e['failure_evidence'],artifact_root=e['artifact_root'],artifact_hashes=e['artifact_hashes'])
    levels=e.get('levels',[]);critical=levels[-1].get('critical_material_utilization',{}) if levels else {}
    failed=strength.get('verdict')=='NO'
    return dict(policy_id=e.get('scoring_policy','nominal-linear-stress-v1'),
        label='Benchmark strength failure' if failed else 'Benchmark strength pass',
        reason_code='ALLOWABLE_EXCEEDED' if failed else 'WITHIN_ALLOWABLE',
        reason='Valid computed stress exceeds the unchanged material allowable in at least one required signed load case.' if failed else 'Valid complete computed stress is within the unchanged material allowables in both required signed load cases.',
        points=0. if failed else CRITERIA['HC-05']['weight'],critical_material_utilization=critical,
        stress_measurement='VALID_COMPLETE_BOTH_SIGNED_LOADS',fem_execution='COMPLETED_BOTH_SIGNED_LOADS')
