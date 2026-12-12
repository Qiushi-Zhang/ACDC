"""Regenerate public schemas, vocabulary and score map from executable sources."""
import json,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'vendor/release044/evaluator/engine'))
from typed_schemas import documents
from typed_registry import public
from registry import CRITERIA,public as methods
for target in (P/'packet',P/'designer_packet'):
 for name,schema in documents().items():(target/name.replace('.json','.schema.json')).write_text(json.dumps(schema,indent=2)+'\n')
 (target/'design_manifest.full.schema.json').write_text(json.dumps(documents()['design_manifest.json'],indent=2)+'\n')
 (target/'typed_registry.json').write_text(json.dumps(public(),indent=2)+'\n')
 f=target/'criteria.json'
 if f.exists():
  d=json.loads(f.read_text())
  for k,c in d['criteria'].items():c['weight']=CRITERIA[k]['weight']
  f.write_text(json.dumps(d,indent=2)+'\n')
(P/'packet/methods.json').write_text(json.dumps(methods(),indent=2)+'\n')
print('Exported exact typed schemas, registry and weights; freeze source separately after validation.')
