"""Saved native-shaped records and installed NumPy; no CAD/API/evaluation."""
import ast,copy,json,math,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent))
W=HERE.parents[3];T=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125/adaptive_hillclimb_206'
RUNTIME=T/'reviews/208/D0/mass_preparation175/runtime_unchanged.json'
sys.path.insert(0,json.loads(RUNTIME.read_text())['cadlibs'])
import numpy as np
import selective_worker as worker

def saved(experiment):
 p=json.loads((T/f'reviews/{experiment}/D0/mass_preparation175/plan.json').read_text())
 e=json.loads(Path(p['prior_engineering']).read_text())
 return p,e,next(r for r in e['results'] if r['method']=='metrics')
def native_shape(experiment):
 p,e,row=saved(experiment);row=copy.deepcopy(row)
 d=row['evidence']['declared_metric']['evidence'];d['J_output_kg_m2']=np.float64(d['J_output_kg_m2']);return row

class BoundaryTests(unittest.TestCase):
 def test_parent_clean_reproduces_saved_native_shape_failure(self):
  for exp in (208,210):
   with self.subTest(experiment=exp),self.assertRaisesRegex(worker.ProtocolError,'Not JSON at .*/declared_metric/evidence/J_output_kg_m2'):worker.clean_result(native_shape(exp))
 def test_normalized_saved_rows_equal_ordinary_json_boundary(self):
  for exp in (208,210):
   row=native_shape(exp);result=worker.normalize_native_result(row)
   self.assertEqual(result,json.loads(json.dumps(row,allow_nan=False)))
   self.assertIs(type(result['evidence']['declared_metric']['evidence']['J_output_kg_m2']),float)
   self.assertIs(type(row['evidence']['declared_metric']['evidence']['J_output_kg_m2']),np.float64)
 def test_actual_insert_expression_yields_supported_numpy_scalar(self):
  p,e,row=saved(208);inserts=json.loads((Path(p['submission'])/'structural_interfaces.json').read_text())['nominal_inserts'];r=next(x for x in inserts if x['id']=='ins_out0')
  mass=next(x for x in json.loads((T/'reviews/208/D0/mass_scope175/independent_mass_diagnosis.json').read_text())['omitted_units'] if x['insert']==r['id'])['mass_g']
  source=W/'RSS-pre-exp-supervised-206-p/vendor/release044/evaluator/engine/benchmark_metrics.py'
  node=next(n for n in ast.walk(ast.parse(source.read_text())) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='iz' for t in n.targets))
  axis=np.asarray(r['insertion_axis'],float);axis/=np.linalg.norm(axis)
  value=eval(compile(ast.Expression(node.value),str(source),'eval'),{'m':mass,'radius':float(r['thread'][1:])/2,'length':r['insert_length_mm'],'a':axis})
  self.assertIs(type(value),np.float64);self.assertGreater(value,0);self.assertTrue(isinstance(value,float));self.assertEqual(json.loads(json.dumps(value,allow_nan=False)),float(value))
  motion=next(x for x in row['evidence']['declared_metric']['evidence']['occurrences'] if x.get('instance')=='carrier2')['motion'];self.assertEqual(motion['spin_rate'],1.)
 def test_saved_selected_dispatch_keeps_every_other_producer_and_runs_once(self):
  for exp in (208,210):
   p,e,old=saved(exp);compiled=json.loads(Path(p['prior_compiled']).read_text());prior={r['id']:r for r in e['results']};calls=[];checkpoints=[]
   def execute(job,current):self.assertNotIn('metrics',current);calls.append(job['id']);return native_shape(exp)
   result,executed=worker.execute_selected(compiled,prior,['metrics'],execute,lambda c:c['jobs'],lambda:None,lambda *args:checkpoints.append(True))
   self.assertEqual(calls,['metrics']);self.assertEqual(executed,['metrics']);self.assertEqual(len(checkpoints),1)
   self.assertEqual({k:v for k,v in result.items() if k!='metrics'},{k:v for k,v in prior.items() if k!='metrics'})
 def test_nonfinite_python_and_numpy_rejected(self):
  for v in (float('nan'),float('inf'),float('-inf'),np.float64('nan'),np.float64('inf')):
   with self.subTest(value=str(v)),self.assertRaises(worker.ProtocolError):worker.normalize_native_result({'value':v})
 def test_unsupported_numpy_and_objects_not_custom_coerced(self):
  for v in (np.int64(3),np.float32(1.5),np.asarray([1.,2.]),object(),{1,2}):
   with self.subTest(kind=type(v).__name__),self.assertRaises(worker.ProtocolError):worker.normalize_native_result({'value':v})
 def test_nonstring_keys_cannot_be_coerced_or_collide(self):
  for row in ({1:'x'},{1:'x','1':'y'},{'nested':{None:'x'}}):
   with self.assertRaisesRegex(worker.ProtocolError,'Non-string key'):worker.normalize_native_result(row)
 def test_protected_markers_precede_unserializable_scalars(self):
  for marker in ({'error_type':'AccountingFault'},{'error':'SpendLimit'},{'type':'Cancelled'},{'status':'CANCELLED'},{'reason':'INTEGRITY_HALT changed'}):
   with self.assertRaises(worker.IntegrityFailure):worker.normalize_native_result({'unsupported':object(),'evidence':[{'nested':marker,'numeric':np.float64(1.)}]})
 def test_protected_execute_exception_propagates(self):
  class Protected(BaseException):pass
  def execute(*args):raise Protected('inert protected exception')
  with self.assertRaises(Protected):worker.execute_selected({'jobs':[{'id':'x','method':'metrics'}]},{},['x'],execute,lambda c:c['jobs'],lambda:None,lambda *args:None)
 def test_failed_serialization_cannot_checkpoint(self):
  checkpoints=[]
  with self.assertRaises(worker.ProtocolError):worker.execute_selected({'jobs':[{'id':'x','method':'metrics'}]},{},['x'],lambda *args:{'id':'x','method':'metrics','value':np.float32(1)},lambda c:c['jobs'],lambda:None,lambda *args:checkpoints.append(True))
  self.assertEqual(checkpoints,[])
 def test_tuple_follows_ordinary_json_and_repeated_alias_allowed(self):
  shared={'value':np.float64(2.)};row={'tuple':(shared,shared)};self.assertEqual(worker.normalize_native_result(row),json.loads(json.dumps(row,allow_nan=False)))
 def test_circular_container_rejected(self):
  row={};row['cycle']=row
  with self.assertRaisesRegex(worker.ProtocolError,'Circular native JSON'):worker.normalize_native_result(row)
 def test_large_integer_and_negative_zero_preserved(self):
  row={'integer':10**80,'negative_zero':np.float64(-0.)};got=worker.normalize_native_result(row);self.assertEqual(got['integer'],row['integer']);self.assertEqual(math.copysign(1,got['negative_zero']),-1)

if __name__=='__main__':unittest.main(verbosity=2)
