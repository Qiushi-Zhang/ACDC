"""Development-only hash refresh; never run inside an active experiment.
This records bytes, not validation. It does not mark a release ready.
"""
from pathlib import Path
import json,hashlib
P=Path(__file__).resolve().parents[1];S=P/'vendor/release044'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
lock=json.loads((P/'release.lock.json').read_text());lock.update(release_id='explicit-operating-joints-170',files={str(p.relative_to(S)):sha(p) for p in S.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'})
lock['source_sha256']=digest(lock['files']);(P/'release.lock.json').write_text(json.dumps(lock,indent=2)+'\n')
def update(x):
 if isinstance(x,dict):
  for k,v in x.items():
   if k=='release_sha256':x[k]=lock['source_sha256']
   else:update(v)
 elif isinstance(x,list):
  for v in x:update(v)
for f in (P/'config').glob('*.json'):
 d=json.loads(f.read_text());update(d);f.write_text(json.dumps(d,indent=2)+'\n')
print(lock['source_sha256'])
