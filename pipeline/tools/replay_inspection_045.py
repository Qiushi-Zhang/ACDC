"""Read-only actual D0 diagnostic routing with scripted actions and real CAD.

No paid model, FEM rerun, design edit, or experiment continuation is performed.
This tests the new trigger/evidence/tool path on the preserved failing report.
"""
import argparse
import json
import time
from pathlib import Path
from mechascent.config import read
from mechascent.files import tree, sha, digest, write
from mechascent.information import resolve
from mechascent.cad_information import dispatch
from mechascent.release import verify

p=argparse.ArgumentParser();p.add_argument('--report',type=Path,required=True)
p.add_argument('--submission',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
raw=read(a.report);before=tree(a.submission);prior=sha(a.report);source_binding=verify()
assert all(before.get(k)==v for k,v in raw['input_hashes'].items()) and raw['source_unchanged'] is True
calls=[];tool_results=[];deadline=time.monotonic()+90
body=read(a.submission/'design_manifest.json')['stages'][0]['sun']['instance']

def scripted(problem,limit):
    calls.append(problem)
    assert problem['issue']['method']=='all_component_static_strength'
    assert problem['issue']['family']=='EXECUTION_ERROR'
    assert 'certify_axial_escape' not in problem['tools']
    if len(calls)==1:
        logs=[key for key,v in problem['evidence_files'].items() if Path(v['name']).name.startswith('extract_')]
        assert len(logs)==1
        return dict(tool='read_evidence',arguments=dict(evidence_id=logs[0],start_line=1,line_count=120))
    if len(calls)==2:
        assert 'Selected flank does not have one measured normal' in problem['history'][-1]['result']['text']
        return dict(tool='inspect_body',arguments=dict(instance=body,face_start=1,face_count=4))
    response=problem['history'][-1]['result']
    assert response['status']=='MEASURED' and response['instance']==body
    assert response['faces'] and any('measured_normal' in f for f in response['faces'])
    log_id=problem['history'][0]['action']['arguments']['evidence_id']
    return dict(tool='diagnose',arguments=dict(classification='ambiguous_geometry',
        reason='The preserved extraction log rejects inconsistent selected flank normals. A validated geometric interpretation or a separately tested evaluator correction is required; this inspection does not determine stress.',
        evidence_ids=[problem['issue']['id'],log_id],next_action='new_evaluator_revision_required'))

def backend(selected,current,gap):
    result=dispatch(a.submission,a.output/'cad'/str(len(tool_results)),selected,current,gap,deadline)
    tool_results.append(result);return result

state,audit=resolve(raw,a.submission,a.output/'inspection',scripted,backend,deadline,evidence_roots=[a.report.parent])
assert state==raw and digest(state)==digest(raw)
assert audit['agent_calls']==3 and len(tool_results)==1
assert audit['issue_records'][0]['disposition']=='INSPECTED_UNRESOLVED'
assert audit['events'][-1]['validated'] is False
assert tree(a.submission)==before and sha(a.report)==prior and verify()==source_binding
write(a.output/'result.json',dict(status='PASS',scope='Actual saved D0 error, scripted information actions, real read-only CAD tool; NOT live Astra acceptance or a FEM fix',
    transport='SCRIPTED_TEST_DOUBLE',paid_calls=0,scripted_actions=3,real_CAD_tools=1,original_result_sha256=prior,
    original_submission_hashes=before,release=source_binding,inspection_audit_sha256=sha(a.output/'inspection/audit.json'),
    original_report_unchanged=True,original_submission_unchanged=True,score=None,reran_FEM=False,restarted_experiment=False))
print(json.dumps(dict(status='PASS',paid_calls=0,scripted_actions=3,real_CAD_tools=1,reran_FEM=False)))
