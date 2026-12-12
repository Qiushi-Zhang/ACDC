"""Decision169: exactly one scheduled stage, then mandatory supervisor review."""
from pathlib import Path
from evaluation_lease185 import serial_evaluation
from parallel_stage_locks import experiment_lock, startup_claim, require_parallel_policy, verify_orchestration
import argparse,datetime,fcntl,importlib.util,json,os,sys
sys.dont_write_bytecode=True
W=Path('/home/qiushi/Documents/Codex/2026-11-20/read-home-qiushi-documents-codex-2026/work/mechascent_zero_shot_supervisor_20261125');O=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125';B=O/'adaptive_hillclimb_206'
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--plan-sha256',required=True);parser.add_argument('--check',action='store_true');a=parser.parse_args()
 q=a.plan.resolve().parent;p=json.loads(a.plan.read_text());assert p['experiment']==207, 'Wrong workspace owner';P=Path(p['source']);sys.path.insert(0,str(P))
 from mechascent.files import sha,digest,tree,write
 from mechascent.config import read,load
 from mechascent.release import verify
 from mechascent.runtime import load as runtime_load
 from mechascent.experiment import Experiment
 from mechascent.review_gate import load_history
 def check():
  assert sha(a.plan)==a.plan_sha256 and p['schema']=='supervised-iteration-plan206-v1'
  assert p['authorization']==169 and p['paid_designer_attempts']==1 and p['designs_total']==5 and p['automatic_paid_retries'] is False
  task=read(W/'task.json')['adaptive_hillclimb206'];assert task['authorization']==169 and 'STOP' not in task['status'] and 'CANCEL' not in task['status']
  require_parallel_policy(task,p['experiment']);assert p.get('parallel_authorization')==185 and p.get('max_parallel_evaluations')==4
  verify_orchestration(p['orchestration_checks'],sha)
  slot=[x for x in task['schedule'] if x['experiment']==p['experiment']][0]
  assert p['label']=='D'+str(len(p['history'])) and len(p['history'])<5
  assert Path(p['experiment_output'])==B/'experiments'/str(p['experiment'])/p['label']
  for path,h in p['artifact_hashes'].items():assert sha(path)==h,'Pinned artifact changed: '+path
  assert tree(P)==read(p['package_manifest']) and digest(tree(P))==p['package_sha256'] and verify()==p['release']
  cfg=load(p['config']);assert cfg['revisions']==4
  for k in ['model','provider','reasoning']:assert cfg['designer'][k]==slot[k]
  assert cfg['designer']['seconds']==cfg['evaluator']['seconds']==2400 and cfg['designer']['memory_gib']==10
  assert cfg['evaluator']['model']=='gpt-6-astra' and cfg['evaluator']['reasoning']=='high'
  assert cfg['report_score_policy']=='rss-pre-exp-verified-credit-v1'
  assert read(q/'host_preflight.json')['status']=='PASS' and read(q/'runtime_doctor.json')['status']=='READY'
  load_history(p['history'],p['experiment'],cfg,read(P/'designer_packet/criteria.json')['criteria'])
  boundary=read(p['prerequisite'])
  assert all(boundary.get(k) is True for k in ['audit_complete','personal_inspection_complete','diagnosis_complete'])
  for path,h in boundary['evidence_hashes'].items():assert sha(path)==h
  return cfg,runtime_load(p['runtime'])
 cfg,runtime=check()
 if a.check:print('PINNED_STAGE_CHECK_PASS_NO_API');return
 with experiment_lock(B,p['experiment']):
  with startup_claim(B,q,p['experiment_output']):
   cfg,runtime=check()
   keys={};state=dict(status='LOADING_SAVED_KEYS',time=now(),authorization=169,parallel_authorization=185,plan_sha256=a.plan_sha256,experiment=p['experiment'],label=p['label']);write(q/'startup_status.json',state)
  try:
   os.environ['DBUS_SESSION_BUS_ADDRESS']='unix:path=/run/user/'+str(os.getuid())+'/bus'
   spec=importlib.util.spec_from_file_location('supervised169_store',W/'credential_access_099/store.py');store=importlib.util.module_from_spec(spec);spec.loader.exec_module(store);keys=store.load_required(cfg)
   cfg,runtime=check();exp=Experiment(cfg,runtime,p['experiment_output'],p['ledger'],keys)
   state.update(status='RUNNING',started_at=now());write(q/'startup_status.json',state)
   import mechascent.experiment as experiment_module
   from mechascent.agent.common import Cancelled
   original_evaluation=experiment_module.evaluate_via_runtime
   experiment_module.evaluate_via_runtime=serial_evaluation(original_evaluation,B,q/'evaluation_queue.json',exp.cancel,Cancelled)
   try:exp.run(supervised=read(p['supervised']))
   finally:experiment_module.evaluate_via_runtime=original_evaluation
   state.update(status=exp.state['status'],finished_at=now(),review_request=exp.state.get('review_request'))
  except BaseException as exc:
   state.update(status='STOPPED',error_type=type(exc).__name__,finished_at=now())
   raise
  finally:
   keys.clear();write(q/'startup_status.json',state)
  print(json.dumps(state),flush=True)
if __name__=='__main__':main()
