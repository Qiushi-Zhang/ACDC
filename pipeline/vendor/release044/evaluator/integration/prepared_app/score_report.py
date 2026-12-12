"""Read-only consumer adapter. Caller must first verify the immutable release.

This module never starts a run or reads credentials. It validates complete
reports against that release's public rules, including occurrence contributions.
"""
import json,math,runpy
from pathlib import Path

def validate_report(report,release_path,weights):
 root=Path(release_path)
 public=json.loads((root/'contract/methods.json').read_text())
 expected=public['scoring_profiles']['benchmark']
 if report.get('scoring_profile')!=expected:raise ValueError('Scoring profile differs from verified release')
 if weights!={k:v['weight'] for k,v in expected['criteria'].items()}:raise ValueError('Controller weights differ from release')
 rows=report.get('criteria',[])
 if len(rows)!=len(weights) or {r['id'] for r in rows}!=set(weights):raise ValueError('Missing/duplicate criterion')
 total=0.
 partial=None
 for r in rows:
  key=r['id'];rule=expected['criteria'][key].get('score_rule')
  if r.get('status')!='DECIDED' or r.get('verdict') not in ('YES','NO') or not r.get('evidence'):raise ValueError('Incomplete decision')
  if rule:
   if partial is None:partial=runpy.run_path(str(root/'engine/partial_credit.py'))['validate']
   value=partial(r)
  elif key.startswith('SO-'):value=r.get('points')
  else:value=weights[key] if r['verdict']=='YES' else 0.
  if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<=value<=weights[key]:raise ValueError('Invalid criterion contribution')
  total+=value
 if report.get('status')!='COMPLETE' or report.get('feasible')!=all(r['verdict']=='YES' for r in rows):raise ValueError('Completion/feasibility mismatch')
 score=report.get('score')
 if isinstance(score,bool) or not isinstance(score,(int,float)) or not math.isfinite(score) or abs(score-total)>1e-8:raise ValueError('Score arithmetic mismatch')
 return total
