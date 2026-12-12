"""Evaluator-owned dependency semantics, independent of human-readable reasons.

Edges distinguish a required PASS from required measurements. A support NO with
complete geometry is still usable by transmission/FEM. Graph order alone never
implies failure. Every projected zero retains the original unknown and roots.
"""
import copy,hashlib,json
POLICY='necessary-dependency-zero-v2'

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def measured_no(row):
    return (row.get('status')=='DECIDED' and row.get('verdict')=='NO' and bool(row.get('evidence'))
        and not row.get('error') and row.get('decision_basis')!='BENCHMARK_POLICY'
        and row.get('evidence',{}).get('category') not in ('PIPELINE_GAP','EXECUTION_ERROR','SUBMISSION_ERROR'))

def conjunction(key,items,jobs,extra=None):
    missing=[x for x in items if jobs.get(x,{}).get('status')!='DECIDED'
        or jobs[x].get('verdict') not in ('YES','NO') or not jobs[x].get('evidence') or jobs[x].get('error')]
    failures=[x for x in items if x not in missing and jobs[x]['verdict']=='NO']
    ev=dict(obligations=list(items),details=extra or {},incomplete=missing,
        failed_necessary_obligations=failures,complete_coverage=not missing)
    if failures:ev['failure_witnesses']=[dict(id=k,result_sha256=digest(jobs[k])) for k in failures]
    decided=bool(failures) or (bool(items) and not missing)
    return dict(id=key,status='DECIDED' if decided else 'EVALUATOR_ERROR',
        verdict=('NO' if failures else 'YES') if decided else None,evidence=ev,
        measurement_coverage=dict(complete=not missing,unresolved_obligations=missing))

# These are measurement dependencies, not whole-criterion PASS dependencies.
MEASUREMENT_EDGES={'transmission':['inventory','operating_kinematics'], 'SO-INERTIA':['inventory','operating_kinematics','transmission','joint_realization']}
LEGACY_MEASUREMENT_EDGES={'transmission':['bearing_support'], 'SO-INERTIA':['inventory','bearing_support','transmission']}

def blocked_jobs(jobs):
    blocked={}
    support=jobs.get('bearing_support',{})
    if measured_no(support) and not support['evidence'].get('matrix'):
        blocked['bearing_support']=['bearing_support']
    tr=jobs.get('transmission',{});ev=tr.get('evidence',{})
    if ev.get('category')=='PIPELINE_GAP':ev=ev.get('evidence',{})
    if ev.get('dependency_requirements')==['bearing_support'] and 'bearing_support' in blocked and not tr.get('error'):
        blocked['transmission']=blocked['bearing_support']
    # A measured wrong target ratio alone does not block output motion/inertia.
    if measured_no(tr) and (ev.get('motion',{}).get('status')=='PHYSICAL_NO' or ev.get('geometry_failures') or ev.get('reason_code')=='INCOMPATIBLE_MEASURED_TEETH'):
        blocked['transmission']=['transmission']
    metric=jobs.get('metrics',{});me=metric.get('evidence',{})
    if me.get('category')=='PIPELINE_GAP':me=me.get('evidence',{})
    ie=me.get('inertia_result',{}).get('evidence',{})
    if not metric.get('error') and any(k in blocked for k in ie.get('dependency_requirements',[])):
        blocked['SO-INERTIA']=sorted({root for k in ie['dependency_requirements'] if k in blocked for root in blocked[k]})
    return blocked

def project(row,roots,jobs,dependencies):
    original=copy.deepcopy(row)
    if not roots or not all(measured_no(jobs.get(k,{})) for k in roots):raise ValueError('Dependency zero lacks measured root failure')
    proof=dict(policy_id=POLICY,reason_code='NECESSARY_DESIGN_PREREQUISITE_FAILED',
        reason='A verified necessary design prerequisite failed; dependent physical measurement was not completed.',
        original_criterion=original,original_criterion_sha256=digest(original),blocked_dependencies=dependencies,
        causes=[dict(id=k,result_sha256=digest(jobs[k]),result=copy.deepcopy(jobs[k])) for k in roots],measured=False)
    row.update(status='DECIDED',verdict='NO',points=0.,points_bounds=[0.,0.],score_status='DECIDED',
        decision_basis='BENCHMARK_POLICY',policy_id=POLICY,physical_verdict=None,evidence=proof,
        measurement_coverage=dict(complete=False,original_status=original['status']))
    if row['id']=='SO-INERTIA':row['physical_inertia']=None
    return row

def resolve(rows,jobs):
    # Partial-credit units are NOT all failed by a global support failure. The
    # canonical per-body evidence/denominator and unknown bounds remain intact.
    result=copy.deepcopy(rows);blocked=blocked_jobs(jobs)
    edges={'HC-02':['transmission'],'FR-03':['transmission'],'SO-INERTIA':['SO-INERTIA']}
    for row in result:
        if row.get('status')=='DECIDED':continue
        needed=edges.get(row['id'],[])
        roots=sorted({root for k in needed if k in blocked for root in blocked[k]})
        if roots:project(row,roots,jobs,needed)
    return result
