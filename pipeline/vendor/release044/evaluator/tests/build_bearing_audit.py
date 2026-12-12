"""Persist fresh test-owned support fixtures and full read-only worker evidence."""
import json,sys,hashlib
from pathlib import Path
from test_bearing_support import build,run,ROOT
from unittest.mock import patch
out=Path(sys.argv[1]);out.mkdir(exist_ok=False,parents=True)
cases=[('located','YES'),('floating','YES'),('outer_rotates','YES'),('sandwich','YES'),('axial_escape','NO'),('loose_seat','NO'),('single_bearing','NO'),('loose_retainer','NO'),('remote_screw','NO'),('rubbing_thrust','NO'),('unbounded_float','NO'),('transformed','YES'),('omitted_motion',None),('unknown_bearing',None),('solver_fault',None)]
summary={}
for name,expected in cases:
 source=out/'fixtures'/name
 doc=build(source,name if name in {x[0] for x in cases[:11]} else 'located',transform=name=='transformed',rename=name=='transformed')
 if name in ('omitted_motion','unknown_bearing'):
  rot=doc['rotational_support.json']
  if name=='omitted_motion':rot['rotating']=[]
  else:rot['bearings'][0]['type']='spherical_roller'
  (source/'rotational_support.json').write_text(json.dumps(rot,indent=2)+'\n')
 hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir() if p.is_file()}
 if name=='solver_fault':
  with patch('support_network.linprog',side_effect=RuntimeError('intentional offline fault injection')):result=run(source,out/'runs'/name,'bearing')
 else:result=run(source,out/'runs'/name,'bearing')
 status={'omitted_motion':'REJECTED_INPUT','unknown_bearing':'CAPABILITY_ERROR','solver_fault':'EVALUATOR_ERROR'}.get(name,'COMPLETE')
 assert (result['status'],result['verdict'])==(status,expected),(name,result)
 assert all(hashlib.sha256((source/n).read_bytes()).hexdigest()==h for n,h in hashes.items())
 bearing=next((x for x in result.get('results',[]) if x['method']=='bearing_support'),{})
 ev=bearing.get('evidence',{})
 summary[name]=dict(status=status,verdict=expected,input_hashes=hashes,source_unchanged=True,model_calls=result['model_calls'],reason=ev.get('reason'),
  failed_queries=[dict(id=q['id'],unwanted_directions=list(q['unwanted_motion_witnesses'])) for q in ev.get('queries',[])+ev.get('ring_ownership',[]) if q['verdict']=='NO'],
  rubbing_faces=[x['faces'] for x in ev.get('rubbing_contacts',[])],elapsed_seconds=sum(x['elapsed_seconds'] for x in result.get('results',[])))
(out/'comparison.json').write_text(json.dumps(dict(implementation='2.0.0-dev.2',cases=summary,model_calls=0,historical_designs_modified=False,whole_benchmark_eligible=False),indent=2)+'\n')
print(json.dumps({n:{k:r[k] for k in ['status','verdict','elapsed_seconds']} for n,r in summary.items()},indent=2))
