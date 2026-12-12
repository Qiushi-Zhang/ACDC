"""Freeze one authorized design/evaluation stage after a completed review gate.

No API calls. The external launcher owns credentials; the package remains frozen.
"""
import argparse,datetime,json,sys,copy
from pathlib import Path
from parallel_stage_locks import require_parallel_policy, verify_orchestration
sys.dont_write_bytecode=True
W=Path('/home/qiushi/Documents/Codex/2026-11-20/read-home-qiushi-documents-codex-2026/work/mechascent_zero_shot_supervisor_20261125');O=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125';B=O/'adaptive_hillclimb_206'
def main():
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--experiment',type=int,required=True);p.add_argument('--history',type=Path,nargs='*',default=[]);p.add_argument('--prerequisite',type=Path,required=True);p.add_argument('--implementation-checks',type=Path,required=True);p.add_argument('--orchestration-checks',type=Path,required=True);a=p.parse_args()
 assert a.experiment==207, 'Wrong workspace owner';source=a.source.resolve();sys.path.insert(0,str(source))
 from mechascent.files import tree,digest,sha,write
 from mechascent.config import read,load
 from mechascent.release import verify
 from mechascent.review_gate import load_history
 from mechascent.experiment import Experiment,select_best
 from mechascent.agent.efficient import EfficientAdapter,OPT_TOOLS
 schedule=read(B/'schedule.json');schedule=schedule['experiments'] if isinstance(schedule,dict) and 'experiments' in schedule else schedule
 if isinstance(schedule,dict):schedule=schedule.get('schedule',[])
 rows=[r for r in schedule if r['experiment']==a.experiment];assert len(rows)==1
 slot=rows[0];assert slot['total_attempts']==5
 task=read(W/'task.json')['adaptive_hillclimb206'];assert task['authorization']==169 and 'STOP' not in task['status'] and 'CANCEL' not in task['status']
 require_parallel_policy(task,a.experiment);verify_orchestration(a.orchestration_checks,sha)
 index=len(a.history);assert 0<=index<5;label='D'+str(index)
 q=B/'preparation'/str(a.experiment)/label;assert not q.exists(),'Preparation already exists; never overwrite frozen plan';q.mkdir(parents=True)
 cfg=read(O/'rss_astra62_preparation_202/config.json');cfg['name']='supervised-experiment-'+str(a.experiment);cfg['revisions']=4;cfg['release_sha256']=verify()['source_sha256']
 cfg['designer'].update(provider=slot['provider'],model=slot['model'],reasoning=slot['reasoning'])
 write(q/'config.json',cfg);cfg=load(q/'config.json')
 history=[str(x.resolve()) for x in a.history];records,prior,reviews=load_history(history,a.experiment,cfg,read(source/'designer_packet/criteria.json')['criteria'])
 boundary=read(a.prerequisite);assert boundary['audit_complete'] and boundary['personal_inspection_complete'] and boundary['diagnosis_complete']
 for path,h in boundary['evidence_hashes'].items():assert sha(path)==h
 checks=read(a.implementation_checks);assert checks['status']=='PASS' and checks['source']==str(source) and checks['package_sha256']==digest(tree(source))
 runtime=read(O/'assembly_reevaluation_205c_preparation/runtime.json');write(q/'runtime.json',runtime)
 package=tree(source);write(q/'package_manifest.json',package)
 # Construct the actual packet/history layout through the same inputs() method.
 preview=object.__new__(Experiment);preview.root=q/'input_preview';preview.original=cfg;preview.release=verify();preview.state={'best_design':select_best(records),'designs_total':5};preview.supervised={'experiment':a.experiment,'history':history}
 stage,inp,_=preview.inputs(label,'design',prior=prior)
 for role,provider,model,effort,maximum in [('designer',cfg['designer']['provider'],cfg['designer']['model'],cfg['designer']['reasoning'],32768),('sourcing','openai','gpt-6-astra','high',16384)]:
  adapter=EfficientAdapter('claude' if provider=='anthropic' else provider,model,None,'Protocol-only preparation, no inference','Current package input packet is separately hash-bound',OPT_TOOLS if role=='designer' else [],reasoning=effort)
  path,payload=adapter.payload(maximum);write(q/(role+'_payload.json'),dict(path=path,payload=payload))
 write(q/'supervised.json',{'experiment':a.experiment,'history':history})
 p=dict(schema='supervised-iteration-plan206-v1',authorization=169,experiment=a.experiment,slot=slot['slot'],label=label,iteration=index,designs_total=5,source=str(source),package_sha256=digest(package),release=verify(),package_manifest=str(q/'package_manifest.json'),config=str(q/'config.json'),runtime=str(q/'runtime.json'),history=history,supervised=str(q/'supervised.json'),prerequisite=str(a.prerequisite.resolve()),implementation_checks=str(a.implementation_checks.resolve()),expected_inputs=tree(inp),experiment_output=str(B/'experiments'/str(a.experiment)/label),ledger=read(O/'rss_astra62_preparation_202/plan.json')['ledger'],created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),automatic_paid_retries=False,paid_designer_attempts=1,review_required_after_evaluation=True)
 p['parallel_authorization']=185;p['max_parallel_evaluations']=4;p['orchestration_checks']=str(a.orchestration_checks.resolve())
 pinned=[p[k] for k in ['package_manifest','config','runtime','supervised','prerequisite','implementation_checks']]+history+[str(q/'designer_payload.json'),str(q/'sourcing_payload.json'),str(Path(__file__).with_name('launch_iteration_parallel.py')),str(Path(__file__).resolve()),str(Path(__file__).with_name('parallel_stage_locks.py')),str(Path(__file__).with_name('evaluation_lease185.py')),str(Path(__file__).with_name('admission185.py')),str(a.orchestration_checks.resolve())]
 p['artifact_hashes']={path:sha(path) for path in pinned};write(q/'draft_plan.json',p)
 print(json.dumps(dict(status='DRAFT_REQUIRES_HOST_PREFLIGHT',draft_plan=str(q/'draft_plan.json'),inputs=len(p['expected_inputs']),label=label,model=slot['model'],effort=slot['reasoning'])))
if __name__=='__main__':main()
