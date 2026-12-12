import sys,json,tempfile,unittest,hashlib,copy,types
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
from compiler import compile_submission
from execution import execute_jobs,criterion_report
from score_fixture import scored_rows
from registry import METHODS,CRITERIA
from logical_inventory import trace

def minimal(source):
 source.mkdir();(source/'assembly.step').write_text('preflight fixture only')
 d={'profile_version':'mechascent-v2.0','assembly_step_sha256':hashlib.sha256((source/'assembly.step').read_bytes()).hexdigest(),'connections':[]}
 for n,v in [('design_manifest.json',{'instances':[{'instance_id':'a','roles':[]}]}),('structural_interfaces.json',d),('fit_table.json',{'records':[]})]:(source/n).write_text(json.dumps(v))
 return d

def operation(key,n,path,kind='translate'):
 return dict(id=key,process_type=kind,instances=[n],translation_path=path,depends_on=[],requires_connections=[],removes_connections=[],establishes_connections=[],contact_interface_ids=[])

def logical_fixture():
 plan=dict(resources=[],assembly_units=[],initial_states={'body':{'presence':'staged','offset_mm':[0,0,10]},'screw':{'presence':'staged','offset_mm':[0,0,10]}},
  final_requirements={'occurrences':['body','screw'],'connections':[],'logical_inserts':['coil']},
  operations=[operation('body','body',[[0,0,10],[0,0,0]]),operation('insert','coil',[[0,0,3],[0,0,0]],'insert_install'),operation('screw','screw',[[0,0,10],[0,0,0]],'fasten')])
 inserts=[dict(id='coil',face='body:Face1',installation_operation='insert')];screws=[dict(id='screw',insert_id='coil')]
 return plan,inserts,screws

class Core(unittest.TestCase):
 def test_drive_alias_is_identity_not_clearance_waiver(self):
  from nominal import driver_compatibility
  lib=json.loads((ROOT/'reference/baseline_mechanism_v2/tools.json').read_text())['tools'];spec=copy.deepcopy(lib['HEX_2P0'])
  self.assertEqual(driver_compatibility('hex_socket_2.0mm','HEX_2P0',spec,lib)['verdict'],'YES')
  self.assertEqual(driver_compatibility('HEX_1P5','HEX_2P0',spec,lib)['verdict'],'NO')
  self.assertEqual(driver_compatibility('unregistered_socket','HEX_2P0',spec,lib)['category'],'PIPELINE_GAP')
  spec['handle_radius_mm']=.01
  self.assertEqual(driver_compatibility('hex_socket_2.0mm','HEX_2P0',spec,lib)['verdict'],'NO')
 def test_tool_continuity_has_no_physical_failure_fallback(self):
  from tool_procedure import continuity_issue
  o=dict(process_type='insert_install',translation_path=[[0,0,-3],[0,0,0]],tool_tip_path=[[0,0,-100],[0,0,4]],tool_withdrawal_tip_path=[[0,0,7],[0,0,-100]])
  self.assertIsNone(continuity_issue(o));o['tool_withdrawal_tip_path'][0]=[0,0,4]
  r=continuity_issue(o);self.assertEqual(r['expected_withdrawal_start_mm'],[0,0,7])

 def test_schema_only_complete_is_ready_not_engineering_pass(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';minimal(p);r=compile_submission(p);self.assertEqual(r['status'],'READY');self.assertNotIn('verdict',r)
 def test_missing_file_input_error(self):
  with tempfile.TemporaryDirectory() as t:self.assertEqual(compile_submission(t)['status'],'REJECTED_INPUT')
 def test_wrong_hash_input_error(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';d=minimal(p);d['assembly_step_sha256']='0'*64;(p/'structural_interfaces.json').write_text(json.dumps(d));self.assertEqual(compile_submission(p)['status'],'REJECTED_INPUT')
 def test_nonfinite_input_error(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';minimal(p);(p/'fit_table.json').write_text('{"records":[],"x":1e999}');self.assertEqual(compile_submission(p)['status'],'REJECTED_INPUT')
 def test_shape_json_not_object(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';minimal(p);(p/'fit_table.json').write_text('[]');self.assertEqual(compile_submission(p)['status'],'REJECTED_INPUT')
 def test_duplicate_identity(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';minimal(p);(p/'design_manifest.json').write_text(json.dumps({'instances':[{'instance_id':'a'},{'instance_id':'a'}]}));self.assertEqual(compile_submission(p)['status'],'REJECTED_INPUT')
 def test_undeclared_fastener_record(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';minimal(p);(p/'design_manifest.json').write_text(json.dumps({'instances':[{'instance_id':'a','roles':['FASTENER']}]}));self.assertEqual(compile_submission(p)['status'],'REJECTED_INPUT')
 def test_unimplemented_mechanism_is_capability_error(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';d=minimal(p);(p/'design_manifest.json').write_text(json.dumps({'instances':[{'instance_id':'a'},{'instance_id':'b'}]}));d['connections']=[dict(id='c',a='a',b='b',mechanism='snap_flexure',mating_faces=[],free_dofs=[],frame={'origin_mm':[0,0,0],'axis':[0,0,1]},hardware=[],fit_ids=[],assembly_operation_ids=[])]
   (p/'structural_interfaces.json').write_text(json.dumps(d));self.assertEqual(compile_submission(p)['status'],'CAPABILITY_ERROR')
 def test_declared_pass_flags_do_not_change_jobs(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';d=minimal(p);before=compile_submission(p)['jobs'];d['verified']=True;d['PASS']=True;(p/'structural_interfaces.json').write_text(json.dumps(d));self.assertEqual(compile_submission(p)['jobs'],before)
 def test_fault_preserves_other_checks_and_no_score(self):
  module=types.SimpleNamespace(envelope=lambda *_:(_ for _ in ()).throw(RuntimeError('kernel unavailable')),interference=lambda *_:{'category':'ENGINEERING','verdict':'NO','evidence':{'gap':5}})
  jobs=[dict(id='a',method='envelope',arguments={},source_path='one'),dict(id='b',method='interference_compatibility',arguments={},source_path='two')]
  with patch('execution.importlib.import_module',return_value=module):r=execute_jobs({'jobs':jobs,'scope':'interfaces'}, {})
  self.assertEqual(r['status'],'EVALUATOR_ERROR');self.assertEqual(r['checked_obligations'],['a','b']);self.assertEqual(r['demonstrated_failures'],['b']);self.assertIsNone(r['score']);self.assertIsNone(r['verdict'])
 def test_nonbinary_response_is_fault(self):
  module=types.SimpleNamespace(envelope=lambda *_:{'category':'PIPELINE_GAP','verdict':None,'evidence':{'reason':'unsupported'}})
  with patch('execution.importlib.import_module',return_value=module):r=execute_jobs({'jobs':[dict(id='a',method='envelope',arguments={},source_path='one')],'scope':'interfaces'}, {})
  self.assertEqual(r['status'],'EVALUATOR_ERROR');self.assertIsNone(r['verdict'])
 def test_missing_criterion_never_scored(self):self.assertIsNone(criterion_report([])['score'])
 def rows(self):return scored_rows([dict(id=k,status='DECIDED',verdict='YES',evidence={'certificate':'internal test'},points=r['weight']) for k,r in CRITERIA.items()])
 def test_complete_score(self):self.assertAlmostEqual(criterion_report(self.rows())['score'],100)
 def test_zero_point_gate_still_controls_feasibility(self):
  rows=self.rows();next(r for r in rows if r['id']=='RS-01')['verdict']='NO';r=criterion_report(rows);self.assertFalse(r['feasible']);self.assertAlmostEqual(r['score'],100)
 def test_duplicate_criterion_no_score(self):self.assertIsNone(criterion_report(self.rows()+self.rows()[:1])['score'])
 def test_out_of_range_objective_no_score(self):
  rows=self.rows();next(r for r in rows if r['id']=='SO-MASS')['points']=5;self.assertIsNone(criterion_report(rows)['score'])
 def test_no_torque_maximum_is_93_8_without_free_points(self):
  rows=[r for r in self.rows() if r['id']!='HC-05'];r=criterion_report(rows,'benchmark_no_torque')
  self.assertEqual(r['status'],'COMPLETE');self.assertAlmostEqual(r['score'],93.8)
  self.assertAlmostEqual(r['scoring_profile']['maximum_points'],93.8)
  self.assertEqual(r['scoring_profile']['excluded_criteria'],['HC-05'])
  self.assertFalse(r['scoring_profile']['torque_survival_enabled'])
 def test_no_torque_rejects_accidental_strength_result(self):
  self.assertIsNone(criterion_report(self.rows(),'benchmark_no_torque')['score'])
 def test_no_torque_still_requires_remaining_criteria(self):
  rows=[r for r in self.rows() if r['id'] not in ('HC-05','MF-01')]
  self.assertIsNone(criterion_report(rows,'benchmark_no_torque')['score'])
 def test_no_torque_keeps_zero_weight_gates(self):
  rows=[r for r in self.rows() if r['id']!='HC-05'];next(r for r in rows if r['id']=='RS-01')['verdict']='NO'
  r=criterion_report(rows,'benchmark_no_torque');self.assertFalse(r['feasible']);self.assertAlmostEqual(r['score'],93.8)
 def test_original_profile_still_requires_strength(self):
  rows=[r for r in self.rows() if r['id']!='HC-05'];self.assertIsNone(criterion_report(rows)['score'])
 def test_no_torque_requires_full_benchmark_inputs(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'s';minimal(p)
   original=compile_submission(p,'benchmark');new=compile_submission(p,'benchmark_no_torque')
   self.assertEqual(original['issues'],new['issues']);self.assertEqual(new['status'],'REJECTED_INPUT')
 def test_unknown_scope_never_downgrades_to_interfaces(self):
  with tempfile.TemporaryDirectory() as t:
   with self.assertRaises(ValueError):compile_submission(t,'typo')
 def test_logical_insert_without_step_solid(self):
  p,i,s=logical_fixture();r=trace(p,['body','screw'],{},i,s);self.assertEqual(r['verdict'],'YES',r);self.assertEqual(r['evidence']['logical_insert_count'],1)
 def test_screw_before_insert_is_input_error(self):
  p,i,s=logical_fixture();p['operations'][1:]=list(reversed(p['operations'][1:]));self.assertEqual(trace(p,['body','screw'],{},i,s)['category'],'SUBMISSION_ERROR')
 def test_insert_before_receiver_input_error(self):
  p,i,s=logical_fixture();p['operations'][0],p['operations'][1]=p['operations'][1],p['operations'][0];self.assertEqual(trace(p,['body','screw'],{},i,s)['category'],'SUBMISSION_ERROR')
 def test_removed_insert_not_final_installed(self):
  p,i,s=logical_fixture();p['operations'].append(operation('remove','coil',[[0,0,0],[0,0,3]],'insert_remove'));self.assertEqual(trace(p,['body','screw'],{},i,s)['category'],'SUBMISSION_ERROR')

if __name__=='__main__':unittest.main(verbosity=2)
