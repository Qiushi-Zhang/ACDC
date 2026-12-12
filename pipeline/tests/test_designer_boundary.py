import json,tempfile,unittest
from pathlib import Path
from mechascent.config import ROOT
from mechascent.experiment import Experiment,controller_hashes
from mechascent.agent.preparation import packet_prompt
from test_package import config

class DesignerBoundaryTests(unittest.TestCase):
 def test_actual_inputs_and_prompt_exclude_internal_recipes(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);e=Experiment(config(),{},p/'run',p/'ledger',{'openai':'test','anthropic':'test'})
   _,inp,_=e.inputs('D0','design',prior=[])
   prompt,hashes=packet_prompt(ROOT/'designer_packet',inp)
   names={p.name for p in inp.iterdir()}
   for forbidden in ('NOMINAL_DEFORMATION_5.txt','FEM_NOMINAL_0P6.txt','BEARING_SUPPORT_MODEL.txt','methods.json','method_requirements.txt','CLAMP_CLOSURE_7.txt'):
    self.assertNotIn(forbidden,names);self.assertNotIn('BEGIN /inputs/'+forbidden,prompt)
   for phrase in ('split_ring_groove','coupled-split-ring-installation-v1','slotted-annulus','Initial adapter targets'):
    self.assertNotIn(phrase,prompt)
   self.assertIn('contract_extensions.json',prompt)
   self.assertNotIn('previous',names)
   self.assertEqual(set(json.loads((inp/'active_release.json').read_text())), {'source_sha256'})
   self.assertEqual(set(hashes),{p.relative_to(ROOT/'designer_packet').as_posix() for p in (ROOT/'designer_packet').rglob('*') if p.is_file()})
 def test_no_schema_or_scoring_drift(self):
  for p in (ROOT/'packet').glob('*.schema.json'):
   self.assertEqual(p.read_bytes(),(ROOT/'designer_packet'/p.name).read_bytes())
  a=json.loads((ROOT/'packet/methods.json').read_text())['scoring_profiles']['benchmark']['criteria']
  b=json.loads((ROOT/'designer_packet/criteria.json').read_text())['criteria']
  self.assertEqual(set(a),set(b));self.assertEqual(len(b),17)
  for k in a:self.assertEqual(a[k]['weight'],b[k]['weight'])
  self.assertAlmostEqual(sum(c['weight'] for c in b.values()),100)
 def test_legacy_source_kept_separate(self):
  parent=ROOT.parent/'mechascent-experiment-108'
  self.assertNotEqual((ROOT/'release.lock.json').read_bytes(),(parent/'release.lock.json').read_bytes())
  self.assertFalse((parent/'vendor/release044/evaluator/engine/typed_registry.py').exists())
 def test_designer_files_are_integrity_bound(self):
  h=controller_hashes()
  for p in (ROOT/'designer_packet').iterdir():self.assertIn('designer_packet/'+p.name,h)
