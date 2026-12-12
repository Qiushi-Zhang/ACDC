"""HC-05 boundary: only the current worker's compiled jobs authorize a solve.

No submission certificate, prior-result path or designer-written PASS is read.
The numerical child receives this evaluator-owned packet on standard input.
"""
import hashlib,json,os,subprocess,sys
from pathlib import Path
from outcomes import answer,unavailable

ROOT=Path(__file__).resolve().parents[1]
MECHANICAL={'operating_kinematics','joint_realization','inventory','nominal_receiver','installed_thread','screw_head',
 'interference_compatibility','local_clamp','assembly_state','assembly_translation',
 'assembly_tools','driver','bearing_support','external_mounting'}
MANDATORY={'inventory','bearing_support','external_mounting','assembly_state','assembly_translation','transmission'}
INSTALLATION_ONLY={'assembly_translation','assembly_tools','driver'}
FEM_READINESS_METHODS=(MECHANICAL|{'transmission'})-INSTALLATION_ONLY

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def verify_bindings(ctx):
 source=Path(ctx['source']).resolve();hashes=ctx['compiled']['input_hashes']
 for name,digest in hashes.items():
  p=(source/name).resolve()
  if not p.is_relative_to(source) or not p.is_file() or sha(p)!=digest:raise ValueError('Changed/unsafe admitted input: '+name)
 for name,digest in ctx['code_binding'].items():
  p=(ROOT/name).resolve()
  if not p.is_relative_to(ROOT) or sha(p)!=digest:raise ValueError('Changed evaluator binding: '+name)

def admission(ctx,conditional_seated=False,independent=False):
 c=ctx['compiled']
 if ctx.get('scope')!='benchmark' or c.get('status')!='READY' or c.get('scope')!='benchmark':
  raise ValueError('FEM requires current full-format worker admission')
 jobs=c['jobs'];actual=ctx['job_results']
 expected=[j for j in jobs if j['method'] in (FEM_READINESS_METHODS if independent else MECHANICAL|{'transmission'})]
 mandatory=MANDATORY-INSTALLATION_ONLY if independent else MANDATORY
 if 'operating_kinematics.json' in ctx['documents']:mandatory=mandatory|{'operating_kinematics','joint_realization'}
 if not mandatory<={j['method'] for j in expected}:raise ValueError('Mechanical prerequisite coverage absent')
 failures=[]
 for j in expected:
  r=actual.get(j['id'],{})
  if r.get('method')!=j['method'] or r.get('status')!='DECIDED' or not r.get('evidence'):
   failures.append(dict(id=j['id'],reason='Mechanical prerequisite unresolved'))
  elif j['method']=='bearing_support':
   # Operational support NO is not a certificate about the externally anchored
   # FEM load case. Require completed measured geometry, then screen the exact
   # FEM topology downstream; never bypass an incomplete contact audit.
   e=r['evidence']
   if e.get('failed_load_seats'):
    failures.append(dict(id=j['id'],reason='Required finite-area installed load seat failed',required_condition='FINITE_AREA_LOAD_SEAT',condition_failed=True))
   if e.get('circular_contacts') or e.get('edge_contacts168'):
    failures.append(dict(id=j['id'],reason='Edge contact motion is certified but its loaded reaction/stress representation is not implemented',kind='CAPABILITY_GAP',condition_failed=False))
   matrix=e.get('matrix',{})
   if not matrix.get('bodies') or not matrix.get('equalities') or 'unilateral_rows' not in matrix:
    failures.append(dict(id=j['id'],reason='Complete measured support geometry unavailable',required_condition='MEASURED_SUPPORT_GEOMETRY',condition_failed=r.get('verdict')=='NO'))
  elif conditional_seated and j['method'] in {'assembly_translation','assembly_tools','driver'}:
   # Completed installation-path/tool checks do not establish installed-state
   # material overlap. All final-state, local engagement and anchor checks stay.
   if r.get('verdict') not in ('YES','NO'):failures.append(dict(id=j['id'],reason='Unresolved installation evidence'))
  elif j['method'] in MECHANICAL and r.get('verdict')!='YES':
   failures.append(dict(id=j['id'],reason='Seated FEM assumptions not established',engineering_verdict=r.get('verdict'),required_condition='PASS',condition_failed=r.get('verdict')=='NO'))
  elif j['method']=='transmission':
   e=r['evidence']
   # Incorrect target ratio alone does not invalidate a measured mechanical model.
   if e.get('geometry_failures') or not e.get('measured_stages') or e.get('motion',{}).get('status')!='COMPLETE':
    failures.append(dict(id=j['id'],reason='Measured transmission geometry/motion unavailable',required_condition='VALID_TRANSMISSION_MODEL',condition_failed=r.get('verdict')=='NO' and bool(e.get('geometry_failures') or e.get('motion',{}).get('status')=='PHYSICAL_NO' or e.get('reason_code')=='INCOMPATIBLE_MEASURED_TEETH')))
 if failures:return None,failures
 verify_bindings(ctx)
 source=Path(ctx['source']).resolve();hashes=c['input_hashes']
 docs=ctx['documents'];interpreted=docs['_nominal_extensions']
 motors=interpreted.get('motor_supports',[])
 if len(motors)!=1:raise ValueError('Exactly one resolved supplied-motor pair required')
 man=docs['design_manifest.json'];si=docs['structural_interfaces.json']
 insert={r['id']:r for r in si['nominal_inserts']}
 base=[insert[i]['face'] for i in man['ground_interface']['inserts']]
 output=man['output_insert_seat_ids']
 if len(base)!=4 or len(output)!=4 or len(set(base+output))!=8:raise ValueError('Exactly four distinct base and four output insert seats required')
 if any(f.rsplit(':Face',1)[0]!=man['output_instance_id'] for f in output):raise ValueError('Output anchors must belong to declared output')
 packet=dict(schema='worker-fem-admission-v1',source=str(source),input_hashes=hashes,
  code_binding=ctx['code_binding'],prerequisites=[actual[j['id']] for j in expected],
  interpretation=interpreted,connections=si['connections'],anchors=dict(base=base,output=output),
  nominal_mesh_size_mm=.6,scope='benchmark')
 if ctx.get('fem_model_proposals') is not None:packet['model_proposals']=ctx['fem_model_proposals']
 if conditional_seated:packet['diagnostic_scope']='Conditional installed configuration; independent of installation-path feasibility; scoring policy unchanged'
 return packet,[]

def evaluate(ctx,args):
 from fem_outcome_policy import result as zero_result,INDEPENDENCE_POLICY
 try:
  verify_bindings(ctx)
  packet,gaps=admission(ctx,independent=True)
 except (ValueError,KeyError,OSError) as e:return unavailable('EXECUTION_ERROR','all_component_static_strength',dict(reason=str(e)))
 if gaps:
  Path(ctx['output'],'fem_readiness.json').write_text(json.dumps(dict(stage='EARLY_SUBMISSION_FEM_READINESS',status='NOT_READY',reason='Nominal installed-state assumptions not established',prerequisites=gaps),indent=2)+'\n')
  # Incomplete prerequisite execution stays an evaluator error. Completed
  # adverse geometry can legitimately make the nominal FEM model unevaluable.
  rows={g.get('id'):ctx['job_results'].get(g.get('id'),{}) for g in gaps}
  from dependency_rules import measured_no
  decisive=[g for g in gaps if g.get('condition_failed') and measured_no(rows.get(g['id'],{}))]
  if decisive:
   return zero_result(ctx,'READINESS_NOT_ESTABLISHED','A verified necessary installed-state prerequisite failed.',
       dict(prerequisites=gaps,decisive_failures=decisive,current_findings=rows,
            complete_measurement_coverage=not any(r.get('status')!='DECIDED' for r in rows.values())))
  if any(g.get('kind')=='CAPABILITY_GAP' for g in gaps):
   return unavailable('PIPELINE_GAP','all_component_static_strength',dict(reason='Loaded edge contact requires a validated force representation; motion redundancy cannot delete its load path',prerequisites=gaps,physical_strength_verdict=None))
  if any(r.get('status')!='DECIDED' or r.get('verdict') not in ('YES','NO') or not r.get('evidence') for r in rows.values()):
   return unavailable('PIPELINE_GAP','all_component_static_strength',dict(reason='FEM prerequisites were not completely evaluated',reason_code='UNRESOLVED_INSTALLED_STATE_PREREQUISITES',fem_execution='NOT_RUN_UNRESOLVED_PREREQUISITES',dependency_requirements=[g['id'] for g in gaps if rows.get(g['id'],{}).get('status')!='DECIDED'],prerequisites=gaps,physical_strength_verdict=None))
  return zero_result(ctx,'READINESS_NOT_ESTABLISHED',
   'The nominal FEM readiness checks failed: '+ '; '.join(g['id']+': '+g['reason'] for g in gaps),
   dict(prerequisites=gaps,current_findings=rows))
 packet.pop('diagnostic_scope',None)
 packet['assembly_scoring_policy']=INDEPENDENCE_POLICY
 packet['scope_note']='Nominal installed-state FEM; completed installation path/tool failures are scored separately by AS-01.'
 Path(ctx['output'],'fem_readiness.json').write_text(json.dumps(dict(stage='EARLY_SUBMISSION_FEM_READINESS',status='GEOMETRY_READY_TO_SCREEN_TOPOLOGY',boundary_condition_scope='Original installed-state contact, material and anchor laws only',numerical_convergence_guaranteed=False),indent=2)+'\n')
 out=Path(ctx['output'])/'fem';out.mkdir(exist_ok=False)
 sys.path.insert(0,str(ROOT/'fem'))
 try:
  from runtime_env import clean_env
  env=clean_env(out,cad=False)
 finally:sys.path.remove(str(ROOT/'fem'))
 with (out/'runner.log').open('w') as log:
  try:
   subprocess.run(['/usr/bin/python3',str(ROOT/'fem/integrated.py'),str(out)],
    input=json.dumps(packet,allow_nan=False),text=True,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=7200)
  except subprocess.TimeoutExpired as exc:
   log.flush()
   return zero_result(ctx,'TIME_LIMIT_EXCEEDED','FEM exceeded its fixed execution time limit; no valid complete two-sign result was obtained.',dict(timeout_seconds=exc.timeout,stage='integrated FEM'),[out/'runner.log'])
  except (subprocess.SubprocessError,OSError) as exc:
   error=json.loads((out/'error.json').read_text()) if (out/'error.json').is_file() else {}
   return unavailable('EXECUTION_ERROR','all_component_static_strength',dict(reason=str(exc),artifact=str(out),execution_error=error))
 verify_bindings(ctx)
 result=json.loads((out/'result.json').read_text())
 if result.get('status') in ('UNRESOLVED_RIGID_MODES','FEM_UNEVALUABLE'):
  code='RIGID_MODEL_NOT_LOAD_COMPATIBLE' if result['status']=='UNRESOLVED_RIGID_MODES' else result['reason_code']
  if result.get('input_hashes')!=packet['input_hashes'] or result.get('code_binding')!=packet['code_binding'] or result.get('source_unchanged') is not True:
   return unavailable('EXECUTION_ERROR','all_component_static_strength',dict(reason='FEM failure result has stale source/code bindings'))
  return zero_result(ctx,code,result['reason'],result,[out/'admission.json',out/'result.json',out/'runner.log'])
 if result.get('nominal_discrete_verdict') not in ('YES','NO'):
  return unavailable('PIPELINE_GAP','all_component_static_strength',result)
 return answer(result['nominal_discrete_verdict'],'all_component_static_strength',result)


def conditional_admission(ctx):
 """Unscored seated-strength diagnostic; never overwrites a policy-zero row."""
 return admission(ctx,conditional_seated=True)
