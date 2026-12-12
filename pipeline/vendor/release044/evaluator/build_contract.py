"""Publish method requirements and JSON schemas from executable definitions."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'engine'))
from registry import public
from schemas import SCHEMAS,FULL_MANIFEST
out=ROOT/'contract';out.mkdir(exist_ok=True)
(out/'methods.json').write_text(json.dumps(public(),indent=2)+'\n')
for name,schema in SCHEMAS.items():
 (out/(name.replace('.json','.schema.json'))).write_text(json.dumps(dict(schema,**{'$schema':'https://json-schema.org/draft/2020-12/schema'}),indent=2)+'\n')
(out/'design_manifest.full.schema.json').write_text(json.dumps(dict(FULL_MANIFEST,**{'$schema':'https://json-schema.org/draft/2020-12/schema'}),indent=2)+'\n')
(out/'method_requirements.txt').write_text('\n'.join(k+' | '+v['handler']+' | required: '+', '.join(v['required'])+' | contributes to: '+v['criterion'] for k,v in public()['methods'].items())+'\n')
print('Generated contract files from engine registry and schemas')
