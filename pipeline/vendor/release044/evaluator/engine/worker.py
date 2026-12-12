"""Isolated CAD worker. Not an API/model client."""
import argparse,json
from pathlib import Path
import bootstrap
bootstrap.activate()
from cad import objects
from compiler import compile_submission,sha
from execution import execute_jobs,write
from registry import SCOPES,BENCHMARK_SCOPES,criteria_for_scope,scoring_profile

def code_binding():
 root=Path(__file__).resolve().parents[1]
 files=list((root/'fem').glob('*.py'))+list((root/'fem').glob('*.json'))+list((root/'engine').glob('*.py'))+list((root/'contract').glob('*.json'))+list((root/'contract').glob('*.txt'))+[root/'reference/baseline_mechanism_v2/tools.json',root/'engine/baseline_binding.json']
 binding={str(p.relative_to(root)):sha(p) for p in files}
 return binding

def development_binding():
 root=Path(__file__).resolve().parents[2]/'supervisor'
 return {p.name:sha(p) for p in root.glob('*.py')} if root.is_dir() else {}

def run(source,output,scope,catalog=None,previous=None):
 source=source.resolve();output=output.resolve()
 if output.is_relative_to(source):raise ValueError('Evaluation output must be outside the immutable submission')
 output.mkdir(exist_ok=False,parents=True)
 code=code_binding();development=development_binding()
 compiled=compile_submission(source,scope)
 prior=None;selected=None
 if previous is not None:
  previous=Path(previous).resolve()
  if not previous.is_relative_to(output.parent) or previous.is_relative_to(source) or previous==output/'result.json':raise ValueError('Prior result must be a separate sibling development attempt')
  prior=json.loads(previous.read_text())
  from resume_binding import catalog_jobs
  selected=catalog_jobs(prior,compiled,code,bootstrap.BINDING,scope,development)
 write(output/'preflight.json',{k:v for k,v in compiled.items() if k!='documents'})
 if compiled['status']!='READY':
  result=dict(status=compiled['status'],verdict=None,score=None,issues=compiled.get('issues',[]),capability_errors=compiled.get('capability_errors',[]),model_calls=0)
  result['code_binding']=code;result['development_supervisor_binding']=development;result['legacy_binding']=bootstrap.BINDING
  write(output/'result.json',result);return result
 try:
  shapes=objects(source/'assembly.step')
  manifest=compiled['documents']['design_manifest.json']
  if set(shapes)!={p['instance_id'] for p in manifest['instances']}:
   result=dict(status='REJECTED_INPUT',verdict=None,score=None,reason='STEP/manifest inventory mismatch', issues=[dict(reason='STEP/manifest inventory mismatch', missing_from_step=sorted({p['instance_id'] for p in manifest['instances']}-set(shapes)), extra_in_step=sorted(set(shapes)-{p['instance_id'] for p in manifest['instances']}), step_occurrences=len(shapes), manifest_occurrences=len(manifest['instances']))])
  else:
   # Exact face existence is an admission property. Check every submitted face
   # reference before running any mechanical predicate, including nested stacks.
   invalid=[]
   def refs(x):
    if isinstance(x,str) and ':Face' in x:
     try:
      name,index=x.rsplit(':Face',1)
      if name not in shapes or not 1<=int(index)<=len(shapes[name].Faces):invalid.append(x)
     except ValueError:invalid.append(x)
    elif isinstance(x,list):
     for v in x:refs(v)
    elif isinstance(x,dict):
     for v in x.values():refs(v)
   for j in compiled['jobs']:refs(j['arguments'])
   refs(compiled['documents'].get('contract_extensions.json',{}))
   if invalid:result=dict(status='REJECTED_INPUT',verdict=None,score=None,reason='Exact CAD face reference outside inventory',references=sorted(set(invalid)))
   else:
    resources=compiled['documents'].get('assembly_plan.json',{}).get('resources',[])
    fixtures=objects(source/'assembly_fixtures.step') if resources else {}
    if set(fixtures)!=set(resources) or set(fixtures)&set(shapes):
     result=dict(status='REJECTED_INPUT',verdict=None,score=None,reason='Fixture resource inventory differs from fixture STEP')
    else:
     shapes.update(fixtures)
     if scope in BENCHMARK_SCOPES:
      external=objects(source/'external_mounting.step')
      if set(external)&set(shapes):invalid.append('External fixture occurrence identity overlaps product or assembly resources')
      else:
       shapes.update(external)
       refs(compiled['documents']['external_mounting.json'])
     ctx=dict(shapes=shapes,documents=compiled['documents'],source=source,output=output,catalog=catalog,scope=scope,compiled=compiled,code_binding=code)
     if previous is not None:ctx['_bound_prior_fem_artifact_root']=str(previous.parent)
     from typed_contract import validate_geometry
     geometry_issues=validate_geometry(ctx) if not invalid else []
     write(output/'geometry_admission.json',dict(issues=geometry_issues,bearing_proxies=ctx.get('_bearing_proxy_geometry',[])))
     state=None
     if not invalid and not geometry_issues and scope in ('assembly','pilot')+BENCHMARK_SCOPES:
      from adapters import assembly_state
      state=assembly_state(ctx,{})
      write(output/'state_admission.json',state)
     if invalid:result=dict(status='REJECTED_INPUT',verdict=None,score=None,reason='External mounting face outside exact CAD inventory',references=sorted(set(invalid)))
     elif geometry_issues:result=dict(status='REJECTED_INPUT',verdict=None,score=None,issues=geometry_issues)
     else:result=execute_jobs(compiled,ctx,prior,selected)
   if scope in BENCHMARK_SCOPES and result['status']!='REJECTED_INPUT' and 'results' in result:
    from benchmark_score import assemble
    report=assemble(result,ctx)
    result['benchmark_report']=report;result['scoring_profile']=scoring_profile(scope)
    if result['status']=='COMPLETE' and report['status']=='COMPLETE':
     result.update(score=report['score'],feasible=report['feasible'],scope_note=('All seventeen benchmark scoring decisions resolved; HC-05 has an explained policy zero with unmeasured stress. See its strength_report for the precise cause; assembly is scored separately.' if result.get('policy_decisions') else 'All seventeen criteria including nominal uniform0.6mm FEM; no physical-strength certification.' if scope=='benchmark' else 'All sixteen non-FEM criteria under the published nominal models. Static strength is excluded.'))
    else:result.update(status='EVALUATOR_ERROR',verdict=None,score=None,complete_coverage=False)
  changed=[n for n,h in compiled['input_hashes'].items() if sha(source/n)!=h]
  if changed:result=dict(status='EVALUATOR_ERROR',verdict=None,score=None,reason='Source changed during evaluation',files=changed)
  result['input_hashes']=compiled['input_hashes'];result['source_unchanged']=not changed
 except Exception as exc:result=dict(status='EVALUATOR_ERROR',verdict=None,score=None,error=type(exc).__name__,reason=str(exc))
 result['nominal_extension_interpretation']=compiled.get('nominal_extension_interpretation',{})
 result['model_calls']=0
 if code_binding()!=code or development_binding()!=development:result=dict(status='EVALUATOR_ERROR',verdict=None,score=None,reason='Evaluator changed during execution',model_calls=0)
 result['code_binding']=code;result['development_supervisor_binding']=development;result['legacy_binding']=bootstrap.BINDING
 if previous is not None:result['reuse_binding']=dict(previous_result=str(previous),previous_result_sha256=sha(previous),affected_jobs=selected)
 write(output/'result.json',result);return result

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);p.add_argument('--scope',choices=SCOPES,default='interfaces');p.add_argument('--catalog',type=Path);p.add_argument('--previous',type=Path);a=p.parse_args()
 r=run(a.source,a.output,a.scope,a.catalog,a.previous);print(json.dumps({k:r.get(k) for k in ['status','verdict','scope','score','model_calls']}))
