"""Abstract protocol/algebra tests only. No CAD fixture, provider or old design."""
import sys,json,copy,math,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P));sys.path.insert(0,str(P/'vendor/release044/evaluator/engine'))
from material_boolean import differences,BooleanMeasurementError
from clamp_normal import constant_projection
from mechascent import harness_engine as H
from mechascent.rss_scoring import project,feedback
from mechascent.attempt_outcomes import IntegrityFailure
import execution
PROFILE=json.loads((P/'designer_packet/criteria.json').read_text())

class SetProtocol:
    """Finite sets exercise Boolean protocol invariants; never CAD geometry."""
    def __init__(self,items,mode=None):self.items=frozenset(items);self.mode=mode;self.mutated=False
    @property
    def Volume(self):return float('nan') if self.mode=='nan' else len(self.items)
    def isNull(self):return not self.items
    def isValid(self):return self.mode!='invalid'
    def exportBrepToString(self):return repr((sorted(self.items),self.mutated))
    def copy(self):
        if self.mode=='mutating_copy':self.mutated=True
        return SetProtocol(self.items,self.mode)
    def cut(self,b):
        if self.mode=='invalid_output':return SetProtocol([1],'invalid')
        if self.mode=='nonfinite_output':return SetProtocol([1],'nan')
        if self.mode=='wrong_partition':return SetProtocol(self.items)
        if self.mode=='D3' and self.items==b.items:return SetProtocol(self.items)
        return SetProtocol(self.items-b.items)
    def common(self,b):
        if self.mode=='D3' and self.items==b.items:return SetProtocol([])
        return SetProtocol(self.items&b.items)

class BooleanTests(unittest.TestCase):
    def run_diff(self,a,b):
        with patch('material_boolean.detached',side_effect=lambda s:s.copy()):return differences(a,b,1e-6)
    def test_equal(self):self.assertEqual(self.run_diff(SetProtocol([1,2]),SetProtocol([1,2]))['symmetric_difference_mm3'],0)
    def test_different(self):self.assertEqual(self.run_diff(SetProtocol([1,2]),SetProtocol([2,3]))['symmetric_difference_mm3'],2)
    def test_containment(self):self.assertEqual(self.run_diff(SetProtocol([1,2,3]),SetProtocol([2]))['symmetric_difference_mm3'],2)
    def test_D3_consistent_wrong_partition_is_not_designer_failure(self):
        with self.assertRaisesRegex(BooleanMeasurementError,'independent-copy identity failed'):self.run_diff(SetProtocol([1,2],'D3'),SetProtocol([1,2],'D3'))
    def test_partition_violation(self):
        with self.assertRaisesRegex(BooleanMeasurementError,'partition'):self.run_diff(SetProtocol([1,2],'wrong_partition'),SetProtocol([2]))
    def test_bad_outputs(self):
        for mode in ['invalid_output','nonfinite_output']:
            with self.subTest(mode=mode),self.assertRaises(BooleanMeasurementError):self.run_diff(SetProtocol([1,2],mode),SetProtocol([2]))
    def test_original_mutation(self):
        with self.assertRaisesRegex(RuntimeError,'mutated'):self.run_diff(SetProtocol([1,2],'mutating_copy'),SetProtocol([2]))
    def test_bad_inputs(self):
        for mode in ['invalid','nan']:
            with self.subTest(mode=mode),self.assertRaises(BooleanMeasurementError):self.run_diff(SetProtocol([1],mode),SetProtocol([2]))
    def test_no_empty_solid_acceptance(self):
        with self.assertRaises(BooleanMeasurementError):self.run_diff(SetProtocol([]),SetProtocol([2]))
    def test_bad_tolerance(self):
        for x in [0,-1,float('nan'),float('inf')]:
            with self.assertRaises(ValueError):differences(None,None,x)

class NormalTests(unittest.TestCase):
    def test_plane(self):self.assertEqual(constant_projection('Plane',None,[0,0,1],[1,1]),1)
    def test_curved_radial_unknown_for_positive_or_negative_samples(self):
        for samples in [[1,1],[-1,0],[0,0]]:self.assertIsNone(constant_projection('Cylinder',[0,0,1],[1,0,0],samples))
    def test_constant_cylinder_projection(self):self.assertEqual(constant_projection('Cylinder',[0,0,1],[0,0,1],[0,0]),0)
    def test_constant_cone_projection(self):self.assertEqual(constant_projection('Cone',[0,0,1],[0,0,1],[.7,.7]),.7)
    def test_unsupported_surface(self):self.assertIsNone(constant_projection('BSplineSurface',None,[0,0,1],[1]))
    def test_nonfinite_or_empty(self):
        for samples in [[],[float('nan')]]:
            with self.assertRaises(ArithmeticError):constant_projection('Plane',None,[0,0,1],samples)
    def test_inconsistent_analytic_samples(self):
        with self.assertRaises(ArithmeticError):constant_projection('Cone',[0,0,1],[0,0,1],[.2,.7])

class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.modules=patch.dict(sys.modules,{'assembly_failure_policy':types.SimpleNamespace(valid_result=lambda *a:False),'fem_outcome_policy':types.SimpleNamespace(valid_result=lambda *a:False)})
        self.modules.start();self.addCleanup(self.modules.stop)
    def job(self,key,method='inventory'):return dict(id=key,method=method,arguments={},source_path='abstract-protocol')
    def test_scoped_submission_error_not_global_rejection(self):
        handler=types.SimpleNamespace(evaluate=lambda *a:dict(category='SUBMISSION_ERROR',verdict=None,evidence={'reason':'record violation'}))
        with patch.object(H.importlib,'import_module',return_value=handler):r=H.execute_one({},self.job('inventory'))
        self.assertEqual(r['status'],'SUBMISSION_ERROR');self.assertEqual(r['evidence']['category'],'SUBMISSION_ERROR')
    def test_kernel_error_attribution(self):
        def fail(*a):raise BooleanMeasurementError('independent-copy identity failed')
        with patch.object(H.importlib,'import_module',return_value=types.SimpleNamespace(evaluate=fail)):r=H.execute_one({},self.job('inventory'))
        self.assertEqual(r['status'],'EVALUATOR_ERROR');self.assertEqual(r['error'],'BooleanMeasurementError')
    def test_protected_exception_not_swallowed(self):
        def fail(*a):raise IntegrityFailure('changed source')
        with patch.object(H.importlib,'import_module',return_value=types.SimpleNamespace(evaluate=fail)),self.assertRaises(IntegrityFailure):H.execute_one({},self.job('inventory'))
    def test_standalone_exec_continues_independent_jobs(self):
        calls=[]
        def handler(ctx,args):
            calls.append(args['i']);return dict(category='SUBMISSION_ERROR' if args['i']==0 else 'ENGINEERING',verdict=None if args['i']==0 else 'YES',evidence={'abstract':True})
        jobs=[dict(self.job('x'+str(i)),arguments={'i':i}) for i in range(3)]
        with patch.object(execution.importlib,'import_module',return_value=types.SimpleNamespace(evaluate=handler)):
            r=execution.execute_jobs({'scope':'interfaces','jobs':jobs},{})
        self.assertEqual(calls,[0,1,2]);self.assertEqual(r['status'],'EVALUATOR_ERROR');self.assertEqual(r['results'][1]['verdict'],'YES')
    def test_harness_continues_all_scoped_jobs_and_assembles(self):
        # Actual dispatch loop; schema/CAD context supplied as abstract boundary
        # mocks, not a submitted CAD fixture or physical acceptance test.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'input';source.mkdir();case=root/'case';case.mkdir()
            jobs=[self.job('assembly_state','assembly_state'),self.job('inventory'),self.job('envelope','envelope')]
            compiled={'status':'READY','jobs':jobs,'documents':{},'input_hashes':{},'scope':'interfaces'}
            called=[]
            def one(ctx,job):
                called.append(job['id']);return dict(job,status='SUBMISSION_ERROR' if job['id']=='assembly_state' else 'DECIDED',verdict=None if job['id']=='assembly_state' else 'YES',evidence={'abstract':True})
            with patch.dict(sys.modules,{'bootstrap':types.SimpleNamespace(activate=lambda:None),'benchmark_score':types.SimpleNamespace(assemble=lambda raw,ctx:dict(status='EVALUATOR_ERROR',criteria=[]))}),patch('compiler.compile_submission',return_value=compiled),patch('mechascent.design_restrictions.check',return_value=None),patch.object(H,'imports'),patch.object(H,'verify',return_value={}),patch.object(H,'context',return_value=({'job_results':{}},None)),patch.object(H,'execute_one',side_effect=one),patch.object(H,'closure',return_value={j['id'] for j in jobs}):
                r=H.run(dict(source=str(source),case_root=str(case),input_hashes={},tool='run_checks',arguments={'group':'all'}))
            self.assertEqual(set(called),{j['id'] for j in jobs});self.assertIn('benchmark_report',r);self.assertNotEqual(r['status'],'REJECTED_INPUT')
    def test_typed_route_accepts_independent_capabilities(self):
        from mechascent.typed_evaluate import evaluate
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'submission_contract.json').write_text('{}');calls=[]
            class Harness:
                def __init__(self,*a,**kw):self.output=root;self.raw={};self.before={};self.binding={};self.started=0;self.criteria={}
                def call(self,name,args):calls.append(name);self.raw={'status':'CAPABILITY_ERROR','independent_checks_available':True} if name=='prepare_checks' else {'status':'EVALUATOR_ERROR'}
                def finish(self,*a):return {'status':'EVALUATOR_ERROR'}
            with patch('mechascent.harness.Harness',Harness),patch('mechascent.release.imports'):
                evaluate(root,root/'out',{'evaluator':{'seconds':5}})
            self.assertEqual(calls,['prepare_checks','run_checks'])

class ScoreTests(unittest.TestCase):
    def report(self,row):return dict(status='EVALUATOR_ERROR',score=None,feasible=None,criteria=[row])
    def test_binary_contradiction_is_zero_not_credit(self):
        for verdict,value in [('NO',5.27),('YES',3)]:
            r=project(self.report(dict(id='HC-03',status='DECIDED',verdict=verdict,points=value)),PROFILE)
            self.assertEqual(r['score'],0);self.assertIn('contradict',str(r))
    def test_verified_binary_preserved(self):
        r=project(self.report(dict(id='HC-03',status='DECIDED',verdict='YES',points=5.27)),PROFILE);self.assertEqual(r['score'],5.27)
    def test_scoped_cause_and_credit_preserved(self):
        report=self.report(dict(id='HC-03',status='DECIDED',verdict='YES',points=5.27));report['criteria'].append(dict(id='AS-01',status='EVALUATOR_ERROR',points=None,evidence={'obligations':['assembly_state']}))
        raw={'results':[{'id':'assembly_state','status':'SUBMISSION_ERROR','evidence':{'category':'SUBMISSION_ERROR','evidence':{'reason':'acting participant absent'}}}]}
        r=project(report,PROFILE,raw);self.assertEqual(r['score'],5.27);f=feedback(r,raw);self.assertIn('acting participant absent',str(f));self.assertIn('DESIGNER_SUBMISSION_VIOLATION',str(next(c for c in f['criteria'] if c['criterion']=='AS-01')))

class AdditionalTests(unittest.TestCase):
    def test_sourcing_survives_independent_submission_error(self):
        from mechascent.sourcing_route import ready
        profile=json.loads((P/'config/rss-pre-exp-sonnet-high.json').read_text())
        rows=[dict(id=k,status='PENDING_AGENT' if k=='SRC-01' else 'EVALUATOR_ERROR',verdict=None) for k in PROFILE['criteria']]
        jobs=[dict(id='inventory',status='DECIDED'),dict(id='assembly_state',status='SUBMISSION_ERROR'),dict(id='catalog',status='PENDING_AGENT')]
        raw=dict(status='EVALUATOR_ERROR',benchmark_report={'criteria':rows},results=jobs,expected_obligations=[x['id'] for x in jobs],checked_obligations=[x['id'] for x in jobs])
        h=types.SimpleNamespace(config=profile,criteria=PROFILE['criteria'],raw=raw)
        self.assertTrue(ready(h));jobs[0]['status']='SUBMISSION_ERROR';self.assertFalse(ready(h))
    def test_successful_strength_report_uses_current_weight(self):
        from fem_outcome_policy import report
        r=report({'verdict':'YES','evidence':{'levels':[{'critical_material_utilization':{'abstract':.4}}]}})
        self.assertEqual(r['points'],PROFILE['criteria']['HC-05']['weight'])
        self.assertEqual(report({'verdict':'NO','evidence':{}})['points'],0)
    def test_harness_protected_response_survives_worker_boundary(self):
        from mechascent.harness import Harness
        from mechascent.files import digest
        with tempfile.TemporaryDirectory() as d:
            h=Harness.__new__(Harness);h.view=Path(d);h.output=Path(d);h.tool_calls=1;h.deadline=math.inf;h.binding={}
            h.backend=lambda *a:dict(status='EVALUATOR_ERROR',error_type='IntegrityFailure',reason='changed',binding={'inputs':{},'release':{},'tool':'run_checks','arguments_sha256':digest({})})
            with self.assertRaises(IntegrityFailure):h.engine('run_checks',{})

if __name__=='__main__':unittest.main()

class CheckpointChecks(unittest.TestCase):
 def test_full_obligation_population_no_missing_checks_pass(self):
  from mechascent.engineering_checkpoint import save
  from mechascent.files import write
  import tempfile,json
  from pathlib import Path
  compiled={'jobs':[{'id':'a','method':'driver'},{'id':'b','method':'driver'}]}
  binding={'inputs':{},'release':{}};state={'input_hashes':{},'release':{},'results':{'a':dict(id='a',method='driver',status='DECIDED',verdict='YES',evidence={'test':True})}}
  with tempfile.TemporaryDirectory() as tmp:
   target=Path(tmp)/'engineering_report.json'
   def aggregate(raw,ctx):
    self.assertEqual([r['id'] for r in raw['results']],['a','b']);self.assertEqual(raw['results'][1]['status'],'NOT_EVALUATED')
    return {'criteria':[]}
   self.assertTrue(save(target,compiled,state,{},binding,aggregate));before=target.read_bytes()
   def broken(raw,ctx):raise ValueError('Malformed criterion producer')
   self.assertFalse(save(target,compiled,state,{},binding,broken));self.assertEqual(target.read_bytes(),before)
   self.assertEqual(json.loads(target.with_name('checkpoint_failure.json').read_text())['error_type'],'ValueError')
 def test_checkpoint_binding_and_protected_errors_halt(self):
  from mechascent.engineering_checkpoint import save
  from mechascent.attempt_outcomes import IntegrityFailure
  import tempfile
  from pathlib import Path
  with tempfile.TemporaryDirectory() as tmp:
   with self.assertRaises(IntegrityFailure):save(Path(tmp)/'x.json',{'jobs':[]},{'input_hashes':{'changed':True},'release':{},'results':{}},{},{'inputs':{},'release':{}})
