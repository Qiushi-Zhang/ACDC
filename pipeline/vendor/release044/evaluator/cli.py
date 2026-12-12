#!/usr/bin/env python3
"""MechAscent v2 commands. No controller or paid-model entry point."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'engine'))
from registry import public,SCOPES,BENCHMARK_SCOPES,scoring_profile
from compiler import compile_submission

def main():
 p=argparse.ArgumentParser(description='MechAscent v2 contract-driven offline evaluation')
 sub=p.add_subparsers(dest='command',required=True)
 sub.add_parser('methods')
 for name in ['preflight','evaluate']:
  q=sub.add_parser(name);q.add_argument('source',type=Path);q.add_argument('--scope',choices=SCOPES,default='benchmark')
  if name=='evaluate':
   q.add_argument('--output',type=Path,required=True);q.add_argument('--catalog',type=Path)
 a=p.parse_args()
 if a.command=='methods':print(json.dumps(public(),indent=2));return 0
 if a.command=='preflight':
  r=compile_submission(a.source,a.scope)
  if a.scope in BENCHMARK_SCOPES:
   r['release_eligibility']='EXPERIMENTAL: launch requires separate hash-bound integrated-release validation'
   r['scoring_profile']=scoring_profile(a.scope)
  print(json.dumps({k:v for k,v in r.items() if k!='documents'},indent=2));return 0 if r['status']=='READY' else 2
 import bootstrap
 bootstrap.activate()
 from common import command
 out=a.output.resolve()
 if out.is_relative_to(a.source.resolve()):p.error('Evaluation output must be outside the submission')
 if out.exists() or (out.parent/(out.name+'.cad.log')).exists():p.error('Choose a new output path; existing attempts are preserved')
 env={'PYTHONPATH':str(ROOT/'engine')+':'+str(bootstrap.LEGACY)+':'+json.loads((bootstrap.LEGACY/'settings.json').read_text())['freecad']+'/usr/lib'}
 try:
  argv=[ROOT/'engine/worker.py',a.source.resolve(),out,'--scope',a.scope]
  if a.catalog:argv+=['--catalog',a.catalog.resolve()]
  command(argv,out.parent/(out.name+'.cad.log'),cad=True,timeout=7200 if a.scope in BENCHMARK_SCOPES else 1200,extra_env=env)
  r=json.loads((out/'result.json').read_text())
 except Exception as exc:
  out.mkdir(parents=True,exist_ok=True);r=dict(status='EVALUATOR_ERROR',verdict=None,score=None,error=type(exc).__name__,reason=str(exc),model_calls=0)
  (out/'result.json').write_text(json.dumps(r,indent=2)+'\n')
 print(json.dumps({k:r.get(k) for k in ['status','scope','verdict','score','model_calls']},indent=2))
 return 0 if r['status']=='COMPLETE' else 2

if __name__=='__main__':sys.exit(main())
