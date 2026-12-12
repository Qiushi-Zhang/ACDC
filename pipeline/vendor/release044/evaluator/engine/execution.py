"""One result per compiled obligation. Never score an incomplete evaluation."""
import importlib,hashlib,json,time,math
from pathlib import Path
from registry import METHODS,CRITERIA,PROFILE,VERSION,criteria_for_scope,scoring_profile

def write(path,data):Path(path).write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')

def execution_plan(compiled):
 """Measure installed-state FEM readiness first; independent checks follow.

 The canonical report/obligation ordering stays unchanged. No job is omitted
 or duplicated, and bearing support still precedes transmission.
 """
 jobs=compiled['jobs']
 if compiled.get('scope')!='benchmark' or not any(j['method']=='all_component_static_strength' for j in jobs):return jobs
 from fem_adapter import FEM_READINESS_METHODS
 return ([j for j in jobs if j['method'] in FEM_READINESS_METHODS]+
         [j for j in jobs if j['method']=='all_component_static_strength']+
         [j for j in jobs if j['method'] not in FEM_READINESS_METHODS|{'all_component_static_strength'}])

def execute_jobs(compiled,ctx,prior=None,selected=None):
 if (prior is None)!=(selected is None):raise ValueError('Affected-job execution requires both bound prior results and selected jobs')
 previous={}
 if prior is not None:
  selected=set(selected)
  expected=[j['id'] for j in compiled['jobs']]
  rows=prior.get('results',[])
  if [r.get('id') for r in rows]!=expected or prior.get('expected_obligations')!=expected:raise ValueError('Prior obligation order/coverage differs')
  if not selected or selected-set(expected):raise ValueError('Unknown or empty affected jobs')
  # Only independent catalog evidence currently has a validated leaf rerun.
  # Broader dependency closures need their own implementation and tests.
  if any(j['method']!='catalog' for j in compiled['jobs'] if j['id'] in selected):raise ValueError('Affected-job dependency adapter is not validated')
  for j,r in zip(compiled['jobs'],rows):
   if r.get('method')!=j['method'] or r.get('source_path')!=j['source_path']:raise ValueError('Prior obligation binding differs')
  previous={r['id']:r for r in rows}
 results=[]
 ctx['job_results']={}
 indices={j['id']:i for i,j in enumerate(compiled['jobs'])};executed=[]
 for job in execution_plan(compiled):
  job_index=indices[job['id']];executed.append(job['id'])
  if prior is not None and job['id'] not in selected:
   import copy
   reused=copy.deepcopy(previous[job['id']]);results.append(reused);ctx['job_results'][job['id']]=reused
   if (job['method']=='all_component_static_strength' and ctx.get('_bound_prior_fem_artifact_root') and
       reused.get('evidence',{}).get('policy_id')=='unevaluable-fem-zero-v1'):
    ctx['_current_fem_zero_receipt']=copy.deepcopy(reused['evidence'])
   continue
  t=time.monotonic()
  if ctx.get('output'):
   write(Path(ctx['output'])/'progress.json',dict(status='RUNNING',job_index=job_index,id=job['id'],method=job['method'],total=len(compiled['jobs'])))
  try:
   mod,name=METHODS[job['method']]['handler'].split(':')
   r=getattr(importlib.import_module(mod),name)(ctx,job['arguments'])
   from assembly_failure_policy import valid_result
   from fem_outcome_policy import valid_result as valid_fem_zero
   if r.get('category')=='ENGINEERING' and r.get('verdict') in ('YES','NO') and r.get('evidence'):
    row=dict(status='DECIDED',verdict=r['verdict'],evidence=r['evidence'])
   elif valid_fem_zero(ctx,job,r):
    row=dict(status='DECIDED',verdict='NO',evidence=r['evidence'],decision_basis='BENCHMARK_POLICY',
     physical_strength_verdict=None,fem_execution=r['evidence']['fem_execution'],policy_id=r['evidence']['policy_id'])
   elif valid_result(ctx,job,r):
    row=dict(status='DECIDED',verdict='NO',evidence=r['evidence'],decision_basis='BENCHMARK_POLICY',physical_strength_verdict=None,fem_execution='NOT_RUN_ASSEMBLY_FAILURE')
   elif r.get('category')=='SUBMISSION_NAMING_ERROR':
    row=dict(status='SUBMISSION_NAMING_ERROR',verdict=None,evidence=r,reason='Exact published identifier required; scoped policy scoring follows')
   elif r.get('category')=='SUBMISSION_ERROR':
    row=dict(status='SUBMISSION_ERROR',verdict=None,evidence=r,reason='Scoped submission violation; independent checks continue')
   else:
    # Data passed preflight. Any inability to decide is our defect, never an
    # unsupported physical NO or a zero-point certification gap.
    row=dict(status='EVALUATOR_ERROR',verdict=None,evidence=r,
     reason='Admitted obligation did not yield a supported binary result')
  except Exception as exc:
   from outcomes import reraise_protected
   reraise_protected(exc)
   row=dict(status='EVALUATOR_ERROR',verdict=None,error=type(exc).__name__,reason=str(exc))
  results.append(dict(row,id=job['id'],method=job['method'],source_path=job['source_path'],elapsed_seconds=time.monotonic()-t))
  ctx['job_results'][job['id']]=results[-1]
  if ctx.get('output'):
   obligations=Path(ctx['output'])/'obligations';obligations.mkdir(exist_ok=True)
   write(obligations/(str(job_index).zfill(4)+'.json'),results[-1])
  # Scoped runtime violations do not stop independent obligations.
 results.sort(key=lambda r:indices[r['id']])
 errors=[r['id'] for r in results if r['status']!='DECIDED'];no=[r['id'] for r in results if r['verdict']=='NO' and r.get('decision_basis')!='BENCHMARK_POLICY']
 policy=[r['id'] for r in results if r.get('decision_basis')=='BENCHMARK_POLICY']
 return dict(profile=PROFILE,implementation=VERSION,status='REJECTED_INPUT' if any(r['status']=='REJECTED_INPUT' for r in results) else 'EVALUATOR_ERROR' if errors else 'COMPLETE',
  verdict=None if errors else ('NO' if no else 'YES'),scope=compiled['scope'],results=results,
  expected_obligations=[j['id'] for j in compiled['jobs']],checked_obligations=[r['id'] for r in results],
  complete_coverage=not errors,demonstrated_failures=no,evaluator_errors=errors,
  policy_decisions=policy,
  execution_order=executed,
  affected_jobs=sorted(selected) if selected is not None else None,
  reused_obligations=[j['id'] for j in compiled['jobs'] if j['id'] not in selected] if selected is not None else [],
  score=None,model_calls=0,
  scope_note='Binary result covers only the selected scope under its published nominal models; no automatic whole-benchmark claim.')

def criterion_report(results,scope='benchmark'):
 """Strict terminal score contract for the future integrated stage producers.

 This function does not execute or validate physical checks. Only internal stage
 producers may call it; no designer-supplied certificate file is accepted.
 """
 criteria=criteria_for_scope(scope);profile=scoring_profile(scope)
 rows={};errors=[]
 for row in results:
  key=row.get('id')
  if key in rows or key not in criteria:errors.append(dict(criterion=key,reason='Unexpected/duplicate criterion'));continue
  rows[key]=row
 for key in criteria:
  r=rows.get(key)
  if not r:errors.append(dict(criterion=key,reason='Required stage did not return'));continue
  if r.get('status')!='DECIDED' or r.get('verdict') not in ('YES','NO') or not r.get('evidence'):
   errors.append(dict(criterion=key,reason='No complete decision certificate'))
  if key.startswith('SO-') and (isinstance(r.get('points'),bool) or not isinstance(r.get('points'),(int,float)) or not math.isfinite(r['points']) or not 0<=r['points']<=criteria[key]['weight']):
   errors.append(dict(criterion=key,reason='Invalid bounded objective contribution'))
  if key in ('FR-02','MF-01'):
   from partial_credit import validate
   try:
    if validate(r) is None:errors.append(dict(criterion=key,reason='Occurrence contributions unresolved; retain fixed-denominator bounds'))
   except (ValueError,KeyError,TypeError) as exc:errors.append(dict(criterion=key,reason=str(exc)))
  if key=='SRC-01':
   from sourcing_credit import validate as validate_sourcing
   try:
    if validate_sourcing(r) is None:errors.append(dict(criterion=key,reason='Purchased-unit sourcing contributions unresolved'))
   except (ValueError,KeyError,TypeError) as exc:errors.append(dict(criterion=key,reason=str(exc)))
 if errors:
  # A bounded exact score needs every contribution. A valid necessary failure
  # can already prove infeasibility; preserve unknowns and their coverage.
  bad={e['criterion'] for e in errors if e['reason'] not in ('No complete decision certificate','Occurrence contributions unresolved; retain fixed-denominator bounds','Purchased-unit sourcing contributions unresolved')}
  failures=[key for key,r in rows.items() if key not in bad and r.get('status')=='DECIDED' and r.get('verdict')=='NO' and r.get('evidence') and not r.get('error')]
  return dict(status='EVALUATOR_ERROR',score=None,feasible=False if failures else None,known_failed_criteria=failures,
      complete_coverage=False,errors=errors,criteria=list(rows.values()),scoring_profile=profile)
 score=math.fsum(r['points'] if key.startswith('SO-') or key in ('FR-02','MF-01','SRC-01') else (criteria[key]['weight'] if r['verdict']=='YES' else 0) for key,r in rows.items())
 return dict(status='COMPLETE',score=score,feasible=all(r['verdict']=='YES' for r in rows.values()),criteria=list(rows.values()),scoring_profile=profile)
