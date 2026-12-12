"""One authorized fresh four-design full benchmark with nominal uniform0.6mm FEM."""
import copy,json,math,os,shutil,subprocess,sys,threading,time,uuid
from pathlib import Path
from .common import ROOT,now,digest,safe_files,write_json,redact,BudgetStop
from .engine import copy_tree
from .designer import DesignerStage
from .efficient import OPT_ENVIRONMENT
from .admission import REQUIRED,inspect
ITEM_METHODS={
 'ASSEMBLY':{'assembly_state','assembly_translation','assembly_tools'},
 'BEARING':{'bearing_support'},
 'ENVELOPE':{'envelope'},
 'HARDWARE':{'interference_compatibility','nominal_receiver','installed_thread','screw_head','driver','local_clamp','output_inserts'}}

def config():return json.loads((ROOT/'config/experiment.json').read_text())
def file_hashes(root):return {str(p.relative_to(root)):digest(p) for p in safe_files(root) if '__pycache__' not in p.parts}
def static_hashes(root):
 out={}
 for folder in ['app','config','packet','web','design_checks','evaluator']:
  out.update({folder+'/'+k:v for k,v in file_hashes(root/folder).items()})
 return out

def verify_release(path=None):
 path=Path(path or ROOT/'evaluator').resolve()
 manifest=json.loads((path/'pilot_release.json').read_text())
 actual={k:v for k,v in file_hashes(path).items() if k!='pilot_release.json'}
 if actual!=manifest['files']:raise ValueError('Frozen evaluator content differs from its release manifest')
 return dict(path=str(path),sha256=digest(path/'pilot_release.json'),implementation=manifest['implementation'])

def require_preflight(root,cfg):
 freeze=json.loads((root/'cohort_freeze.json').read_text())
 if freeze['files']!=static_hashes(root):raise ValueError('Controller/task/evaluator changed after freeze')
 if cfg!=config() or cfg['iterations']!=4 or cfg['designer']['provider']!='claude' or cfg['designer']['model']!='claude-fable-5-2' or cfg['designer']['reasoning']!='high' or cfg['scope']!='benchmark' or cfg.get('progression_policy') not in ('strict','incomplete_feedback'):raise ValueError('Authorized model/count/config mismatch')
 if json.loads((root/'preflight/result.json').read_text())['status']!='READY':raise ValueError('Runtime preflight not ready')
 verify_release()


def summarize(raw,release):
 rows=raw.get('results',[]);ids=[r['id'] for r in rows]
 coverage_ok=bool(ids) and len(ids)==len(set(ids)) and ids==raw.get('expected_obligations')==raw.get('checked_obligations') and raw.get('complete_coverage') is True
 report=raw.get('benchmark_report',{})
 complete=raw['status']=='COMPLETE' and report.get('status')=='COMPLETE' and coverage_ok
 criteria=report.get('criteria',[])
 # Retain all criteria even for admission/execution failures. These are explicitly
 # unvisited, never zero-point physical failures.
 weights={k:dict(weight=w) for k,w in config()['criterion_weights'].items()}
 if not complete:
  found={r['id'] for r in criteria}
  criteria=criteria+[dict(id=k,status='NOT_EVALUATED',verdict=None,evidence=dict(reason='No supported criterion certificate returned')) for k in config()['item_ids'] if k not in found]
 expected=set(config()['item_ids'])
 if complete:
  if {r['id'] for r in criteria}!=expected or len(criteria)!=len(expected):raise ValueError('Incomplete full criterion coverage')
  if report.get('scoring_profile',{}).get('excluded_criteria')!=[]:raise ValueError('FEM exclusion mismatch')
  if abs(report['scoring_profile']['maximum_points']-100.0)>1e-8:raise ValueError('Scoring profile mismatch')
  from .score_report import validate_report
  points=validate_report(report,release['path'],config()['criterion_weights'])
  if not math.isfinite(report['score']) or abs(points-report['score'])>1e-8:raise ValueError('Score arithmetic mismatch')
 return dict(status='COMPLETE' if complete else raw['status'] if raw['status']!='COMPLETE' else 'EVALUATOR_ERROR',
  score=report['score'] if complete else None,score_max=100.0,score_kind='full_nominal_fem_weighted_points',
  scoped_feasible=report.get('feasible') if complete else None,criteria=criteria,evaluator_release=release,
  engineering_verdict=('YES' if report['feasible'] else 'NO') if complete else None,
  raw_status=raw['status'],obligation_coverage_verified=coverage_ok,model_calls=raw.get('model_calls',0),
  not_a_whole_benchmark_score=False,torque_survival_enabled=True,excluded_criteria=[])

class Pipeline(DesignerStage):
 def __init__(self,keys,cfg=None):
  self.cfg=copy.deepcopy(cfg or config());require_preflight(ROOT,self.cfg)
  if (ROOT/'latest.json').exists():raise ValueError('This experiment already has a run; duplicate designs forbidden')
  self.keys=keys;self.cancel=threading.Event();self.id=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+uuid.uuid4().hex[:8]
  self.root=ROOT/'runs'/self.id;self.root.mkdir(parents=True,exist_ok=False);(self.root/'private').mkdir(mode=0o700)
  self.frozen=self.root/'private/frozen';copy_tree(ROOT/'packet',self.frozen)
  self.release=verify_release();self.state=dict(id=self.id,status='READY',created=now(),config=self.cfg,current_stage=None,stages={},designs={f'D{i}':{'status':'PENDING','score':None} for i in range(4)},events=[])
  write_json(self.root/'protocol.json',dict(configuration=self.cfg,packet_hashes=file_hashes(self.frozen),controller_freeze_sha256=digest(ROOT/'cohort_freeze.json'),evaluator=self.release,model_documentation='https://platform.claude.com/docs/en/models/fable-5-2/overview',designs_authorized=4,coaching='none',scope='Complete benchmark; HC-05 nominal0.6mm FEM'))
  write_json(ROOT/'latest.json',{'id':self.id,'path':str(self.root)});self.save()
 def save(self):
  write_json(self.root/'status.json',self.state);self.plot()
 def event(self,kind,message,stage=None):
  e=dict(time=now(),kind=kind,stage=stage,message=redact(message,self.keys.values()));self.state['events']=(self.state['events']+[e])[-120:]
  with (self.root/'events.jsonl').open('a') as f:f.write(json.dumps(e)+'\n')
  self.save()
 def inputs(self,name,role,current=None,prior=None,submission_complete=True):
  stage=self.root/'private'/name;inp=stage/'inputs';copy_tree(self.frozen,inp)
  for i,(design,report) in enumerate(prior or []):
   base=inp/'previous'/f'D{i}';base.mkdir(parents=True)
   if design:copy_tree(design,base/'design')
   for n in ['feedback.txt','eval_result.json','raw_result.json','failure.json']:
    if report and (report/n).is_file():shutil.copyfile(report/n,base/n)
  write_json(inp/'contract.json',dict(role='design',iteration=name,required_files=REQUIRED,optional_representation_extension='contract_extensions.json',extension_policy='Preserve a physically explicit unsupported mechanism; never change geometry merely to fit an evaluator adapter'))
  environment=OPT_ENVIRONMENT.replace('FreeCAD, Gmsh and CalculiX:','FreeCAD:').replace('- Python packages can be installed in /home/agent or a venv. You may bootstrap pip if needed.','- Additional network installation is disabled; use supplied runtimes.')
  (inp/'environment.md').write_text('DESIGN SANDBOX: network is restricted to the approved web broker. Do not run FEM or other AI models. CAD and ordinary analytical checks are allowed.\n'+environment)
  binding=verify_release(self.release['path'])
  if binding!=self.release:raise ValueError('Input contract release mismatch')
  copy_tree(Path(binding['path'])/'contract',inp/'active_contract')
  write_json(inp/'active_release.json',dict(evaluator=binding,contract_hashes=file_hashes(inp/'active_contract')))
  (inp/'task.txt').write_text((inp/'task.txt').read_text()+'\nRead active_release.json and active_contract for the current published model conventions. HC-05 uses uniform nominal0.6mm FEM. Unsupported mechanisms remain evaluator gaps, not physical failures.\n')
  write_json(stage/'feedback_carryover.json',dict(input_hashes=file_hashes(inp),previous_count=len(prior or [])))
  return stage,inp,REQUIRED
 def snapshot(self,stage,name,role,required,sandbox,deadline,final):
  if time.monotonic()>=deadline:raise BudgetStop('Submission arrived after cumulative deadline')
  sandbox.call('stop_jobs',{});source=stage/'workspace/submission';admission=inspect(source,self.release,deadline)
  geometry=sandbox.call('validate_step',{'path':'/workspace/submission/assembly.step'})
  if geometry.get('error'):raise ValueError(geometry['error'])
  before=file_hashes(source);dest=self.root/'submissions'/name/uuid.uuid4().hex[:12];copy_tree(source,dest)
  if before!=file_hashes(dest) or before!=file_hashes(source):raise ValueError('Submission mutated during snapshot')
  if time.monotonic()>=deadline:raise BudgetStop('Submission validation exceeded cumulative deadline')
  write_json(dest.parent/(dest.name+'.manifest.json'),dict(files=before,admission=admission,accepted_at=now(),final=final))
  for p in safe_files(dest):p.chmod(0o444)
  return dest
 def preserve_partial(self,i):
  source=self.root/'private'/f'D{i}'/'workspace/submission';dest=self.root/'incomplete'/f'D{i}'
  if source.exists():copy_tree(source,dest)
  else:dest.mkdir(parents=True)
  return dest
 def evaluate(self,label,design,release=None):
  release=verify_release((release or self.release)['path']);stage=self.state['stages'].setdefault(label,dict(status='STARTING',started=now(),elapsed_seconds=0,attempts=[],model_calls=0))
  attempt=len(stage['attempts']);folder=self.root/'evaluations'/label/f'A{attempt:03}';folder.mkdir(parents=True,exist_ok=False)
  budget=self.cfg['evaluator']['seconds'];left=budget-stage['elapsed_seconds']
  if left<=0:raise BudgetStop('Cumulative evaluator stage time exhausted')
  before=file_hashes(design);started=time.monotonic();stage.update(status='RUNNING',phase='PROGRAM',release=release);self.state['current_stage']=label;self.save()
  try:
   with (folder/'worker.log').open('wb') as log:
    proc=subprocess.Popen([sys.executable,str(Path(release['path'])/'cli.py'),'evaluate',str(design),'--scope','benchmark','--output',str(folder/'worker'),'--catalog',str(folder/'catalog')],stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    try:
     while proc.poll() is None:
      request_file=folder/'worker/catalog_request.json'
      if request_file.exists() and not (folder/'catalog/complete.json').exists():
       from .catalog import collect
       request_record=json.loads(request_file.read_text())
       if request_record['source_step_sha256']!=digest(design/'assembly.step') or request_record['destination']!=str((folder/'catalog').resolve()):raise ValueError('Catalog request binding mismatch')
       collect(design,folder/'catalog',self.keys['openai'],self.cfg['evaluator'],stage,started+left,self.cancel,self.save)
      if self.cancel.wait(.5):raise RuntimeError('Cancelled')
      if time.monotonic()-started>=left:raise BudgetStop('Cumulative evaluator stage time exhausted')
     result=folder/'worker/result.json'
     raw=json.loads(result.read_text()) if result.exists() else dict(status='EVALUATOR_ERROR',verdict=None,score=None,reason='Worker exited without a result',results=[])
    finally:
     if proc.poll() is None:
      import signal
      os.killpg(proc.pid,signal.SIGKILL);proc.wait()
  except Exception as exc:
   failure=dict(status='CANCELLED' if self.cancel.is_set() else 'BUDGET_EXHAUSTED' if isinstance(exc,BudgetStop) else 'EVALUATOR_ERROR',error=type(exc).__name__,reason=redact(str(exc),self.keys.values()),score=None)
   write_json(folder/'failure.json',failure)
   if self.cancel.is_set() or isinstance(exc,BudgetStop):
    stage['attempts'].append(dict(folder=str(folder),status='INTERRUPTED',release=release))
    raise
   raw=dict(failure,verdict=None,results=[])
  finally:
   stage['elapsed_seconds']+=time.monotonic()-started
   self.save()
  if file_hashes(design)!=before:raise RuntimeError('Published submission changed during evaluation')
  raw['model_calls']=json.loads((folder/'catalog/complete.json').read_text())['model_calls'] if (folder/'catalog/complete.json').exists() else 0
  report=summarize(raw,release);report.update(input_hashes=before,source_unchanged=True,evaluator_usage=stage.get('evaluator_usage',{}),uncertain_token_reserve=stage.get('uncertain_token_reserve',0),attempted_model_calls=stage.get('attempted_model_calls',0),uncertain_model_calls=stage.get('uncertain_model_calls',0))
  write_json(folder/'raw_result.json',raw);write_json(folder/'eval_result.json',report)
  lines=['FULL BENCHMARK; HC-05 uniform nominal0.6mm FEM; constraints and additive score are separate.',f"Status: {report['status']}; score: {report['score']} / 100.0; feasible: {report['scoped_feasible']}."]
  for item in report['criteria']:
   lines.append(item['id']+': '+str(item['verdict'])+'; '+json.dumps(item.get('evidence',{})))
  for obligation in raw.get('results',[]):
   if obligation.get('verdict')!='YES':lines.append(json.dumps(obligation,ensure_ascii=False))
  if report['status']=='REJECTED_INPUT':lines.append('Invalid submission: '+json.dumps(raw.get('issues',raw.get('reason',{}))))
  elif report['status']!='COMPLETE':lines.append('Evaluator/representation gap: no physical failure or numeric score may be inferred. Preserve this design for a generic evaluator repair.')
  if report['status']!='COMPLETE':lines.append(json.dumps({k:raw[k] for k in ['reason','issues','capability_errors'] if k in raw}))
  (folder/'feedback.txt').write_text('\n'.join(lines)+'\n')
  stage['attempts'].append(dict(folder=str(folder),status=report['status'],release=release,elapsed_seconds=stage['elapsed_seconds']));stage['status']=report['status'];stage['phase']='FINISHED';self.save()
  return folder,report
 def accepted_evaluation(self,label,design):
  folder,report=self.evaluate(label,design)
  if self.cfg['progression_policy']=='incomplete_feedback' and report['status'] in ('CAPABILITY_ERROR','EVALUATOR_ERROR'):
   self.event('incomplete_feedback','Proceeding with explicit unresolved findings and null total under selected protocol',label)
   return folder,report
  while report['status'] not in ('COMPLETE','REJECTED_INPUT'):
   self.state['status']='WAITING_EVALUATOR_REPAIR';self.state['stages'][label]['status']='WAITING_EVALUATOR_REPAIR';self.save();self.event('evaluator_gap',report['status']+'; no next designer or physical grade',label)
   control=self.root/'control'/(label+'_resume.json');wait_start=time.monotonic()
   while not control.exists():
    if self.cancel.wait(1):return None,None
    if self.state['stages'][label]['elapsed_seconds']+time.monotonic()-wait_start>=self.cfg['evaluator']['seconds']:raise BudgetStop('Evaluator repair wait exhausted the unchanged stage budget')
   self.state['stages'][label]['elapsed_seconds']+=time.monotonic()-wait_start
   request=json.loads(control.read_text());control.rename(control.with_suffix('.consumed_'+uuid.uuid4().hex[:6]+'.json'))
   if request['after_attempt']!=len(self.state['stages'][label]['attempts'])-1:raise ValueError('Repair command does not bind the paused attempt')
   new=verify_release(request['release']);validation=Path(request['validation_record']);v=json.loads(validation.read_text())
   if v.get('status')!='PASS' or v.get('release_manifest_sha256')!=new['sha256']:raise ValueError('Generic repair requires hash-bound passing validation')
   self.release=new;self.state['status']='RUNNING';folder,report=self.evaluate(label,design)
  return folder,report
 def plot(self):
  from .progress_plot import render
  path=self.root/'score_plot.svg';temp=path.with_suffix('.svg.tmp');temp.write_text(render(self.state));temp.replace(path)
 def run(self):
  self.state['status']='RUNNING';self.save();prior=[]
  try:
   for i in range(4):
    name=f'D{i}';self.state['designs'][name]['status']='DESIGNING';self.save();design,ds=self.stage(name,'design',prior=prior)
    if not design:
     if ds['status'] in ('ERROR','CANCELLED'):self.state.update(status=ds['status'],error=ds.get('error'));break
     design=self.preserve_partial(i);folder=self.root/'failures'/name;folder.mkdir(parents=True)
     failure=dict(status='INVALID_INCOMPLETE',score=None,engineering_verdict=None,reason=ds.get('error'),source_unchanged=True)
     write_json(folder/'failure.json',failure);(folder/'feedback.txt').write_text('No complete final submission within the unchanged stage budget. This is a submission outcome, not an engineering failure. '+str(ds.get('error')))
     self.state['designs'][name].update(status='INVALID_INCOMPLETE',submission=str(design),report=str(folder),score=None);prior.append((design,folder));self.save();continue
    self.state['designs'][name].update(status='EVALUATING',submission=str(design));self.save()
    folder,r=self.accepted_evaluation(f'E{i}',design)
    if r is None:self.state['status']='CANCELLED';break
    self.state['designs'][name].update(status='EVALUATED' if r['status']=='COMPLETE' else 'INVALID_SUBMISSION' if r['status']=='REJECTED_INPUT' else 'EVALUATION_INCOMPLETE',report=str(folder),score=r['score'],scoped_feasible=r['scoped_feasible'],items={c['id']:c['verdict'] for c in r['criteria']},evaluator_release=r['evaluator_release']);prior.append((design,folder));self.save()
   else:
    # Final comparison must bind a common evaluator; online feedback is preserved.
    comparison=[];comparison_reports=list(prior)
    while True:
     comparison=[];target=self.release
     for i,(design,folder) in enumerate(comparison_reports):
      if (folder/'eval_result.json').exists():
       r=json.loads((folder/'eval_result.json').read_text())
       if r['evaluator_release']!=self.release:
        folder,r=self.accepted_evaluation(f'E{i}',design)
        if r is None:raise RuntimeError('Final comparison repair cancelled')
        comparison_reports[i]=(design,folder)
       comparison.append(dict(design=f'D{i}',score=r['score'],items=r['criteria'],release=r['evaluator_release'],report=str(folder)))
      else:comparison.append(dict(design=f'D{i}',score=None,status='INVALID_INCOMPLETE'))
     if self.release==target:break
    write_json(self.root/'comparison.json',dict(designs=comparison,maximum=100.0,not_full_benchmark=False,paid_designer_stages=4,extra_designs=0))
    self.state['status']='COMPLETE'
  except Exception as e:self.state.update(status='CANCELLED' if self.cancel.is_set() else 'ERROR',error=redact(str(e),self.keys.values()))
  finally:self.state['finished']=now();self.save();self.event('experiment_finished',self.state['status'])
