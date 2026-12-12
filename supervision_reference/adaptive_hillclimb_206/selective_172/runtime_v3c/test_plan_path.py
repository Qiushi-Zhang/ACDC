"""Inert launch boundary tests; no runtime, CAD, API or real campaign writes."""
import contextlib,importlib.util,io,json,os,sys,tempfile,types,unittest
from pathlib import Path
from unittest import mock
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent))
spec=importlib.util.spec_from_file_location('path_test_runner',HERE/'runner.py');runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)

@contextlib.contextmanager
def cwd(path):
 previous=Path.cwd();os.chdir(path)
 try:yield
 finally:os.chdir(previous)

class PathTests(unittest.TestCase):
 def exercise_check(self,argument,expected):
  seen=[]
  def validate(path,sha):seen.append(path);self.assertTrue(Path(path).is_absolute());self.assertEqual(Path(path).read_text(),'{}');return {},{},{}
  with mock.patch.object(runner,'validate',validate),contextlib.redirect_stdout(io.StringIO()):runner.launch(argument,'hash',True)
  self.assertEqual(seen,[expected])
 def test_relative_resolved_before_initial_validation(self):
  with tempfile.TemporaryDirectory() as td,cwd(td):
   p=Path('plans/plan.json');p.parent.mkdir();p.write_text('{}');self.exercise_check(p,p.resolve())
 def test_absolute_kept_when_caller_cwd_differs(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);p=root/'plan.json';p.write_text('{}');other=root/'other';other.mkdir()
   with cwd(other):self.exercise_check(p,p)
 def test_equivalent_relative_paths_from_two_cwds_bind_same_file(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);p=root/'plan.json';p.write_text('{}');other=root/'other';other.mkdir()
   with cwd(root):self.exercise_check('plan.json',p)
   with cwd(other):self.exercise_check('../plan.json',p)
 def test_changed_runtime_cwd_preserves_child_and_claim_absolute_path(self):
  with tempfile.TemporaryDirectory() as td,cwd(td):
   root=Path(td);p=root/'plans/plan.json';p.parent.mkdir();p.write_text('{}');other=root/'runtime_cwd';other.mkdir();out=root/'out';seen=[];claims=[];commands=[]
   plan={'output':str(out),'runtime':'inert-runtime','ledger':str(root/'ledger/db'),'selective_plan':{'selected_criteria':['SO-MASS']}}
   result={'score':None,'score_projection':{'unresolved_criteria':['FR-02']}}
   def validate(path,sha):
    self.assertEqual(path,p);self.assertEqual(Path(path).read_text(),'{}');seen.append(path);os.chdir(other);return plan,{'evaluator':{'seconds':2400}},{}
   def write(path,value):path=Path(path);path.parent.mkdir(exist_ok=True,parents=True);path.write_text(json.dumps(value))
   def read(path):self.assertEqual(Path(path),out/'evaluation/result.json');return result
   def command(rt,binds,argv):commands.append(argv);return ['inert-child']+argv
   class Process:
    returncode=0
    def __init__(self,*args,**kwargs):pass
    def communicate(self,*args,**kwargs):return None,None
   class Halt(Exception):pass
   mods={'mechascent.files':types.SimpleNamespace(write=write),'mechascent.config':types.SimpleNamespace(read=read),'mechascent.runtime':types.SimpleNamespace(command=command,doctor=lambda *a:{}),'mechascent.attempt_outcomes':types.SimpleNamespace(protected=lambda *a:False,IntegrityFailure=Halt),'mechascent.agent.common':types.SimpleNamespace(Cancelled=Halt),'parallel_evaluation_lease':types.SimpleNamespace(serial_evaluation=lambda fn,*a:fn)}
   with mock.patch.object(runner,'validate',validate),mock.patch.object(runner,'claim_review',lambda plan,path,sha:claims.append(path)),mock.patch.object(runner.subprocess,'Popen',Process),mock.patch.dict(sys.modules,mods),contextlib.redirect_stdout(io.StringIO()):runner.launch('plans/plan.json','hash')
   self.assertEqual(claims,[p]);self.assertGreaterEqual(len(seen),3);self.assertEqual(commands[0][commands[0].index('--child')+1],str(p))
   self.assertTrue(all(x==p for x in seen))
 def test_missing_relative_plan_remains_failure_no_claim_or_fallback(self):
  with tempfile.TemporaryDirectory() as td,cwd(td):
   def validate(path,sha):self.assertEqual(path,Path(td)/'missing.json');path.read_bytes()
   with mock.patch.object(runner,'validate',validate),mock.patch.object(runner,'claim_review') as claim,self.assertRaises(FileNotFoundError):runner.launch('missing.json','hash')
   claim.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
