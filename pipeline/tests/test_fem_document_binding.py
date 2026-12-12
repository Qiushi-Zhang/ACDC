import hashlib,json,sys,tempfile,unittest,importlib.util
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('bound_full_format',ROOT/'vendor/release044/evaluator/fem/full_format.py')
module=importlib.util.module_from_spec(spec)
with patch.dict(sys.modules,{'config':SimpleNamespace(MATERIALS={})}):spec.loader.exec_module(module)

class DocumentBindings(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
  (self.root/'assembly.step').write_bytes(b'unchanged CAD')
  self.docs={'fit_table':{'records':[]}}
  (self.root/'fit_table.json').write_text(json.dumps(self.docs['fit_table']))
  self.packet={'schema':'worker-fem-admission-v1','source':str(self.root),'input_hashes':self.hashes()}
 def hashes(self):return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.iterdir() if p.is_file()}
 def check(self):return module.verify_document_bindings(self.root,self.docs,self.packet)
 def test_schema_valid_no_redundant_hash(self):
  before=self.hashes();self.assertEqual(self.check(),before['assembly.step']);self.assertEqual(self.hashes(),before)
 def test_changed_step_or_document(self):
  for name in ['assembly.step','fit_table.json']:
   with self.subTest(name=name):
    p=self.root/name;old=p.read_bytes();p.write_bytes(old+b' ')
    with self.assertRaisesRegex(ValueError,'Changed/unbound'):self.check()
    p.write_bytes(old)
 def test_missing_binding_and_wrong_source(self):
  del self.packet['input_hashes']['fit_table.json']
  with self.assertRaisesRegex(ValueError,'Changed/unbound'):self.check()
  self.packet['source']=str(self.root/'other')
  with self.assertRaisesRegex(ValueError,'source binding'):self.check()
 def test_explicit_stale_hash_still_rejected(self):
  self.docs['fit_table']['assembly_step_sha256']='0'*64
  (self.root/'fit_table.json').write_text(json.dumps(self.docs['fit_table']));self.packet['input_hashes']=self.hashes()
  with self.assertRaisesRegex(ValueError,'STEP hash mismatch'):self.check()
 def test_legacy_still_requires_hash(self):
  with self.assertRaisesRegex(ValueError,'STEP hash mismatch'):module.verify_document_bindings(self.root,self.docs)
  self.docs['fit_table']['assembly_step_sha256']=self.hashes()['assembly.step']
  (self.root/'fit_table.json').write_text(json.dumps(self.docs['fit_table']))
  module.verify_document_bindings(self.root,self.docs)
 def test_loaded_doc_and_unsafe_paths(self):
  self.docs['fit_table']['records']=[{}]
  with self.assertRaisesRegex(ValueError,'Loaded document differs'):self.check()
  self.packet['input_hashes']['../escape']='0'*64
  with self.assertRaisesRegex(ValueError,'Unsafe'):self.check()

if __name__=='__main__':unittest.main()
