"""Actual runtime/sandbox check, then freeze an already-prepared stage plan."""
from pathlib import Path
import argparse,json,sys,threading,time
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('draft',type=Path);a=p.parse_args();draft=json.loads(a.draft.read_text());P=Path(draft['source']);Q=a.draft.parent;sys.path.insert(0,str(P))
from mechascent.files import sha,tree,digest,write
from mechascent.runtime import doctor,load
from mechascent.agent import sandbox
assert not (Q/'plan.json').exists(),'Plan already frozen'
for path,h in draft['artifact_hashes'].items():assert sha(path)==h
assert digest(tree(P))==draft['package_sha256']
r=doctor(draft['runtime']);write(Q/'runtime_doctor.json',r);assert r['status']=='READY'
sandbox.SETTINGS=load(draft['runtime']);s=sandbox.Sandbox(Q/'sandbox_preflight',time.monotonic()+60,threading.Event(),memory_gib=10,network=False)
try:
 s.start();ping=s.call('ping',{});assert ping['ok']
 write(Q/'host_preflight.json',dict(status='PASS',network=False,memory_gib=10,ping=ping,api_calls=0))
finally:s.close()
for path in [Q/'runtime_doctor.json',Q/'host_preflight.json',Path(__file__)]:draft['artifact_hashes'][str(path.resolve())]=sha(path)
assert digest(tree(P))==draft['package_sha256']
write(Q/'plan.json',draft);print(json.dumps(dict(plan=str(Q/'plan.json'),sha256=sha(Q/'plan.json'),status='FROZEN_NO_API')))
