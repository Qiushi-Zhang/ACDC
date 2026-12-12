"""Persist small test-owned fixtures for independent reproduction, not designs."""
import argparse,json,copy,shutil
from pathlib import Path
from test_cad_pipeline import fixture,assembly_plan
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False,parents=True)
positive=out/'closed_stack';fixture(positive);assembly_plan(positive)
for name in ['wrong_thread','tool_misses_drive','missing_clamp']:
 dest=out/name;shutil.copytree(positive,dest)
 if name=='tool_misses_drive':
  file=dest/'assembly_plan.json';d=json.loads(file.read_text())
  for field in ['tool_tip_path','tool_withdrawal_tip_path']:
   for pt in d['operations'][-1][field]:pt[0]+=100
 else:
  file=dest/'structural_interfaces.json';d=json.loads(file.read_text())
  if name=='wrong_thread':
   d['installed_screws'][0]['thread']['screw_thread']='M3'
   d['installed_screws'][0]['head']['thread']='M3'
  else:d['clamp_stacks']=[]
 file.write_text(json.dumps(d,indent=2)+'\n')
(out/'README.txt').write_text('Test-owned nominal fastening/translation fixtures, not complete planetary gearbox submissions. No design-agent or model calls. All references bind reimported STEP. Only metadata/procedure variants separate negative cases; no historical designs modified.\n')
print(out)
