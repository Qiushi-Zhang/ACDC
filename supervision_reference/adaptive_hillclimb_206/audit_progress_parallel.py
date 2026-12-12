"""Read-only stage bindings, native receipts and settled costs; no review approval."""
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal
import argparse,json,hashlib,sqlite3,math

def main():
 p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 rd=lambda p:json.loads(Path(p).read_text());sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
 digest=lambda x:hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
 plan=rd(a.plan);Q=a.plan.parent;P=Path(plan['source']);R=Path(plan['experiment_output']);cfg=rd(plan['config'])
 assert not a.output.exists(),'Keep previous audit snapshots'
 for name,h in plan['artifact_hashes'].items():assert sha(name)==h,name
 m=rd(plan['package_manifest']);actual={str(x.relative_to(P)):sha(x) for x in P.rglob('*') if x.is_file()}
 assert actual==m and digest(m)==plan['package_sha256']
 freeze=rd(R/'freeze.json');assert digest(rd(R/'experiment.json'))==freeze['config_sha256']
 assert all(sha(P/n)==h for n,h in freeze['controller'].items())
 assert freeze['numerical_runtime']['status']=='PASS' and freeze['numerical_runtime']['files']==1815
 state=rd(R/'status.json');stage=R/'private'/plan['label'];im=rd(stage/'input_manifest.json')
 assert all(sha(stage/'inputs'/n)==h for n,h in im['files'].items())
 assert im['files']==plan['expected_inputs']
 assert im['prior_designs']==['D'+str(i) for i in range(plan['iteration'])]
 sm=rd(stage/'session_manifest.json');assert sm['model']==cfg['designer']['model'] and sm['reasoning']==cfg['designer']['reasoning']
 packet={n:h for n,h in m.items() if n.startswith('designer_packet/')}
 for name,h in packet.items():
  f=stage/'inputs'/Path(name).name;assert sha(f)==h and f.read_text() in sm['initial_prompt']
 completed=[]
 for r in state['records']:
  if r['design']!=plan['label']:continue
  pr=r['score_projection'];assert pr['id']=='rss-pre-exp-verified-credit-v1' and len(pr['criteria'])==17
  assert math.isclose(sum(c['points'] for c in pr['criteria']),r['score'],abs_tol=1e-9)
  assert all(0<=c['points']<=c['weight']+1e-9 for c in pr['criteria'])
  completed.append(dict(design=r['design'],reported_score=r['score'],unresolved_criteria=pr['unresolved_criteria'],resolved_count=17-len(pr['unresolved_criteria']),status=r['status']))
 costs={};db=sqlite3.connect(Path(plan['ledger']).as_uri()+'?mode=ro',uri=True)
 try:
  for role,paths,model,effort in [('designer',R.glob('api_calls/*/accounting.json'),cfg['designer']['model'],cfg['designer']['reasoning']),('sourcing',R.glob('evaluations/*_api/*/accounting.json'),'gpt-6-astra','high')]:
   total=Decimal('0');receipts=[]
   for f in sorted(paths):
    acc=rd(f);req=rd(f.parent/'request.json');res=rd(f.parent/'response.json')
    assert acc['requested_model']==req['model']==res['metadata']['model']==model and acc['requested_effort']==effort
    if model.startswith('claude-'):assert req['thinking']=={'type':'adaptive'} and req['output_config']['effort']==effort
    else:assert req['reasoning']['effort']==res['metadata']['reasoning']['effort']==effort
    assert digest(res)==acc['response_sha256']
    row=db.execute('SELECT actual,status FROM calls WHERE id=?',(acc['id'],)).fetchone();assert row and row[1]=='SETTLED'
    amount=Decimal(acc['estimated_usd']);assert abs(Decimal(row[0])/1000000-amount)<=Decimal('.000001');total+=amount
    receipts.append(dict(id=acc['id'],usd=str(amount),request_sha256=sha(f.parent/'request.json'),response_sha256=sha(f.parent/'response.json'),hosted_search_usd=acc.get('hosted_search_usd')))
   costs[role]=dict(model=model,effort=effort,settled_receipts=len(receipts),recorded_usd=str(total),receipts=receipts)
 finally:db.close()
 now=datetime.now(timezone.utc);startup=rd(Q/'startup_status.json');start=startup['started_at'];end=datetime.fromisoformat(startup['finished_at']) if startup.get('finished_at') else now;elapsed=(end-datetime.fromisoformat(start)).total_seconds()
 current=state.get('current_stage');ss=state.get('stages',{}).get(current,{})
 out=dict(time=now.isoformat(),status='PASS_SCOPED_READ_ONLY_AUDIT',experiment=plan['experiment'],label=plan['label'],run_status=state['status'],current_stage=current,stage_status=ss.get('status'),phase=ss.get('phase'),elapsed_seconds=elapsed,completed=completed,costs=costs,inputs=len(im['files']),packet_files_in_actual_prompt=len(packet),prior_designs=im['prior_designs'],package_sha256=plan['package_sha256'],frozen_files=len(m),plan_sha256=sha(a.plan),numerical_pins=1815,inflight_usage_possible=state['status']=='RUNNING',stop_reason=None if state['status'] in ['RUNNING','AWAITING_SUPERVISOR_REVIEW'] else 'Inspect terminal records',personal_review_approved=False)
 queue=rd(Q/'evaluation_queue.json') if (Q/'evaluation_queue.json').exists() else None
 out['evaluation_queue']=queue
 out['timing_scope']='Whole stage wall time, including any separately recorded evaluation queue; evaluator budget starts after admission'
 if queue and queue['status']=='QUEUED':out['phase']='WAITING_FOR_EVALUATION_RESOURCE';out['inflight_usage_possible']=False
 a.output.write_text(json.dumps(out,indent=2)+'\n')
 print(json.dumps({k:v for k,v in out.items() if k!='costs'}|{'costs':{k:{n:v[n] for n in ['settled_receipts','recorded_usd']} for k,v in costs.items()},'evidence':str(a.output)}))
if __name__=='__main__':main()
