"""User-authorized scoring consequence of a completed AS-01 failure.

No strength measurement is inferred. Current-worker findings alone authorize
the zero; missing checks, input rejection and evaluator errors do not.
"""
import hashlib,json

POLICY_ID='ASSEMBLY_FAILURE_ZERO_9'
ASSEMBLY_METHODS={'assembly_state','assembly_translation','assembly_tools','driver','external_mounting'}
REQUIRED_METHODS=ASSEMBLY_METHODS-{'driver'}

def certificate(ctx):
 c=ctx.get('compiled',{})
 if ctx.get('scope')!='benchmark' or c.get('status')!='READY' or c.get('scope')!='benchmark':return None
 jobs=[j for j in c.get('jobs',[]) if j['method'] in ASSEMBLY_METHODS]
 if not REQUIRED_METHODS<={j['method'] for j in jobs}:return None
 if len({j['id'] for j in jobs})!=len(jobs):return None
 actual=ctx.get('job_results',{});rows=[]
 for j in jobs:
  r=actual.get(j['id'],{})
  if r.get('id')!=j['id'] or r.get('method')!=j['method'] or r.get('status')!='DECIDED' or r.get('verdict') not in ('YES','NO') or not r.get('evidence'):return None
  if r.get('decision_basis')=='BENCHMARK_POLICY':return None
  rows.append(r)
 failed=[r['id'] for r in rows if r['verdict']=='NO']
 if not failed:return None
 hashes={r['id']:hashlib.sha256(json.dumps(r,sort_keys=True,allow_nan=False).encode()).hexdigest() for r in rows}
 return dict(policy_id=POLICY_ID,assembly_criterion='AS-01',assembly_verdict='NO',
  assembly_obligations=[j['id'] for j in jobs],failed_assembly_obligations=failed,current_worker_result_sha256=hashes,
  score_contributions={'AS-01':0.,'HC-05':0.},fem_execution='NOT_RUN_ASSEMBLY_FAILURE',physical_strength_verdict=None,
  reason='User-authorized scoring rule: a verified assembly failure gives AS-01 and HC-05 zero points; strength was not evaluated')

def result(ctx):
 proof=certificate(ctx)
 if proof is None:return None
 return dict(category='BENCHMARK_POLICY',verdict='NO',predicate='all_component_static_strength',evidence=proof)

def valid_result(ctx,job,r):
 return (job['method']=='all_component_static_strength' and r.get('predicate')=='all_component_static_strength'
  and r.get('category')=='BENCHMARK_POLICY' and r.get('verdict')=='NO'
  and r.get('evidence') is not None and r['evidence']==certificate(ctx))
