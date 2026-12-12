"""Unique-directory offline validation; preserve every failed attempt."""
import argparse,json,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'engine'))
import bootstrap
bootstrap.activate()
from common import command
from registry import VERSION
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False,parents=True)
env={'PYTHONPATH':str(ROOT/'engine')+':'+str(bootstrap.LEGACY)+':'+json.loads((bootstrap.LEGACY/'settings.json').read_text())['freecad']+'/usr/lib'}
steps=[]
old=Path('/home/qiushi/Documents/Codex/2026-11-20/read-home-qiushi-documents-codex-2026/work/bearing_rigor_audit')
counter_hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for case in ['gross_gap','remote_correct_refs'] for p in (old/case).rglob('*') if p.is_file()}
steps.append(command(['-m','unittest','discover','-s',ROOT/'tests','-p','test_core.py'],out/'core.log',timeout=60,extra_env={'PYTHONPATH':str(ROOT/'engine')}))
steps.append(command(['-m','unittest','discover','-s',ROOT/'tests','-p','test_supplied_units.py'],out/'supplied_units.log',timeout=60,extra_env={'PYTHONPATH':str(ROOT/'engine')}))
steps.append(command([ROOT/'tests/test_cad_pipeline.py'],out/'cad.log',cad=True,timeout=120,extra_env=env))
steps.append(command([ROOT/'tests/test_bearing_support.py'],out/'bearing.log',cad=True,timeout=180,extra_env=env))
for name in ['test_transmission_model','test_full_units','test_full_mounting']:
 steps.append(command([ROOT/'tests'/(name+'.py')],out/(name+'.log'),cad=True,timeout=180,extra_env=env))
steps.append(command([ROOT/'tests/build_fixtures.py',out/'fixtures'],out/'fixture_build.log',cad=True,timeout=60,extra_env=env))
cases={}
for name,expected in [('closed_stack',('COMPLETE','YES')),('wrong_thread',('COMPLETE','NO')),('tool_misses_drive',('COMPLETE','NO')),('missing_clamp',('REJECTED_INPUT',None))]:
 source=out/'fixtures'/name
 before={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*') if p.is_file()}
 steps.append(command([ROOT/'engine/worker.py',source,out/'runs'/name,'--scope','assembly'],out/(name+'.log'),cad=True,timeout=120,extra_env=env))
 r=json.loads((out/'runs'/name/'result.json').read_text());assert (r['status'],r['verdict'])==expected,(name,r)
 assert all(hashlib.sha256((source/k).read_bytes()).hexdigest()==v for k,v in before.items())
 cases[name]=dict(status=r['status'],verdict=r['verdict'],score=r['score'],source_unchanged=True,model_calls=r['model_calls'])
bootstrap.verify()
assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in counter_hashes.items())
hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for folder in ['engine','tests','contract'] for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts}
(out/'validation.json').write_text(json.dumps(dict(name='MechAscent v2',implementation=VERSION,scoped_pipeline_tests='PASS',whole_benchmark_eligible=False,steps=steps,cases=cases,code_hashes=hashes,counterexample_input_hashes=counter_hashes,historical_counterexamples_unchanged=True,model_calls=0),indent=2)+'\n')
print(json.dumps(cases,indent=2))
