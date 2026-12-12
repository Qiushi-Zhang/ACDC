"""Independent file/receipt assertions; no evaluator import or execution."""
import hashlib
import json
import pathlib
import sqlite3
import sys

P=pathlib.Path
package=P(__file__).resolve().parents[1];dev=package.parent
out=P(sys.argv[1]);base=out.parent
assert not out.exists();out.mkdir()

def load(p):return json.loads(P(p).read_text())
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def files(root):return {str(p.relative_to(root)):sha(p) for p in root.rglob('*') if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts and p.suffix!='.pyc'}

old=dev/'mechascent-experiment-044';plan=load(base/'fable_haiku_continuation_044/plan.json')
lock=load(old/'release.lock.json');source=files(old/'vendor/release044')
assert source==lock['files'] and digest(source)==lock['source_sha256']
assert files(package/'vendor/release044')==source
assert files(package/'vendor/baseline')==files(old/'vendor/baseline')
for f,h in plan['controller'].items():assert sha(old/f)==h
assert digest(plan['controller'])=='b682c82d2594db8b37ac0c4ca70c7a7e4ee54010cbe26d07fc7716dd6fe51a22'
prior=load(base/'frozen_continuation_terminal_audit_044/terminal_audit.json')
assert digest(plan)=='f46bbabfb604f66f9c68d84badc14409d45e60e91238f78e0b671bf2fedff1e8'
root=base/'fable_haiku_continuation_044/runs/fable_medium'
original=base/'fable_haiku_sequence_042/runs/fable_medium/submissions/D0/70ed38527d6f'
submission=root/'submissions/D0/continued_original';assert files(submission)==files(original)
report=root/'evaluations/D0/A000/result.json';raw=load(report)
replay=base/'inspection_actual_d0_045_003';r=load(replay/'result.json');a=load(replay/'inspection/audit.json')
assert r['status']=='PASS' and r['transport']=='SCRIPTED_TEST_DOUBLE' and r['paid_calls']==0
assert r['original_result_sha256']==sha(report) and r['original_submission_hashes']==files(submission)
assert a['original_result_sha256']==digest(raw)==a['final_result_sha256']
assert a['agent_calls']==3 and len(a['issue_records'])==1
assert a['issue_records'][0]['disposition']=='INSPECTED_UNRESOLVED'
assert a['issue_records'][0]['issue']['family']=='EXECUTION_ERROR'
assert a['issue_records'][0]['issue']['method']=='all_component_static_strength'
assert [x['action']['tool'] for x in a['events']]==['read_evidence','inspect_body','diagnose']
assert a['events'][-1]['validated'] is False and a['events'][-1]['score_override'] is None
for identity,record in a['evidence_files'].items():
 assert digest(record)==identity and sha(report.parent/record['name'])==record['sha256']
tool=a['events'][1]['response'];assert tool['status']=='MEASURED'
assert tool['binding']['inputs']==files(submission) and tool['binding']['prior_report_sha256']==digest(raw)
assert tool['binding']['action_sha256']==digest(a['events'][1]['action'])
for f,h in tool['binding']['extension'].items():assert sha(package/'mechascent'/f)==h
assert len(tool['faces'])==4 and any('measured_normal' in f for f in tool['faces'])
tests=base/'inspection_045_tests_003.log';assert '\nRan 84 tests ' in tests.read_text() and tests.read_text().endswith('\nOK\n')
# Ledger is read-only. No implicit budget creation, reset or provider dispatch.
c=sqlite3.connect('file:'+str(base/'api_spend.sqlite')+'?mode=ro',uri=True)
budget=[dict(provider=p,attempts=n,actual_units=actual,reserved_or_uncertain_units=reserve) for p,n,actual,reserve in
 c.execute('SELECT provider,count(*),sum(coalesce(actual,0)),sum(case when actual is null then reserved else 0 end) FROM calls GROUP BY provider')]
assert sum(r['attempts'] for r in budget)==58
assert c.execute('SELECT fault FROM policy').fetchone()[0] is None
c.close()
changed=[n for n,h in files(package).items() if files(old).get(n)!=h]
assert not any(n.startswith(('vendor/','packet/','config/','design_checks/')) for n in changed)
# Pure audit receipt; no claims of live-model acceptance or solved FEM.
result=dict(status='PASS',mechanical_source_unchanged=True,original_controller_unchanged=True,
 original_submission_files_verified=len(files(submission)),mechanical_source_files_verified=len(source),
 old_source_sha256=lock['source_sha256'],old_plan_sha256=digest(plan),
 new_controller_files={n:sha(package/n) for n in sorted(set(plan['controller'])|{'mechascent/inspection.py'})},
 changed_package_files=changed,tests=84,new_tests=31,actual_saved_error_replay=True,real_read_only_CAD_tool=True,
 live_model_acceptance=False,scripted_actions=3,paid_calls=0,reran_FEM=False,restarted_experiment=False,
 current_HC05='UNRESOLVED_EXECUTION_ERROR',budget=budget,
 evidence={'tests':sha(tests),'actual_replay':sha(replay/'result.json'),'actual_inspection':sha(replay/'inspection/audit.json')})
result['new_controller_sha256']=digest(result['new_controller_files'])
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:result[k] for k in ['status','tests','new_tests','new_controller_sha256','paid_calls','reran_FEM']}))
