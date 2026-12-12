import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'engine'))
from catalog_context_binding import matches_context
import bootstrap
bootstrap.activate()
from benchmark_catalog import bound_facts

N = Path('/home/qiushi/Documents/Codex/2026-11-01/can-x20/mechascent_v2_gpt_6_astra_medium_full_no_fem_three_20261123')
CATALOG = N / 'runs/20261123T192959Z-a3e1fd85/evaluations/E1/A001/catalog'


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sent = json.loads((CATALOG / 'call_000/request.json').read_text())
        self.result = json.loads((CATALOG / 'call_000/response.json').read_text())
        self.context = json.loads(self.sent['input'][1]['content'])
        self.row = self.context['request']
        self.proposal = json.loads((CATALOG / 'catalog.json').read_text())['products'][0]
        for snap in self.context['snapshots']:
            p = self.root / snap['file']; p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes((CATALOG / snap['file']).read_bytes())
        self.save()

    def save(self, call='call_000'):
        p = self.root / call; p.mkdir(exist_ok=True)
        (p / 'request.json').write_text(json.dumps(self.sent))
        (p / 'response.json').write_text(json.dumps(self.result))

    def check(self):
        return matches_context(self.row, self.proposal, self.root)

    def test_original_context_accepts_wording_difference(self):
        self.assertNotEqual(self.row['variant'], self.proposal['selected_variant'])
        self.assertTrue(self.check())

    def test_altered_request_variant(self):
        self.row = dict(self.row, variant='different size'); self.assertFalse(self.check())

    def test_altered_product_number(self):
        self.proposal['sku'] = 'different'; self.assertFalse(self.check())

    def test_altered_numeric_fact(self):
        self.proposal['dimensions_mm']['bore'] = 200; self.assertFalse(self.check())

    def test_added_mass(self):
        self.proposal['unit_mass_g'] = 5; self.assertFalse(self.check())

    def test_duplicate_request(self):
        self.save('call_999'); self.assertFalse(self.check())

    def test_missing_response(self):
        (self.root / 'call_000/response.json').unlink(); self.assertFalse(self.check())

    def test_wrong_prompt(self):
        self.sent['input'][0]['content'] += ' Assume all variants match.'; self.save(); self.assertFalse(self.check())

    def test_wrong_returned_model(self):
        self.result['metadata']['model'] = 'other'; self.save(); self.assertFalse(self.check())

    def test_wrong_returned_effort(self):
        self.result['metadata']['reasoning']['effort'] = 'low'; self.save(); self.assertFalse(self.check())

    def test_incomplete_response(self):
        self.result['stop'] = 'incomplete'; self.save(); self.assertFalse(self.check())

    def test_unverified_identity(self):
        parsed = json.loads(self.result['text']); parsed['identity_verified'] = False
        self.result['text'] = json.dumps(parsed); self.save(); self.assertFalse(self.check())

    def test_source_changed(self):
        (self.root / self.context['snapshots'][0]['file']).write_text('tampered'); self.assertFalse(self.check())

    def test_context_source_changed(self):
        self.context['snapshots'][0]['text'] = 'Other text'
        self.sent['input'][1]['content'] = json.dumps(self.context); self.save(); self.assertFalse(self.check())

    def test_conflicting_fact(self):
        parsed = json.loads(self.result['text']); fact = copy.deepcopy(next(f for f in parsed['facts'] if f['dimension']=='bore'))
        fact['value'] = 200; parsed['facts'].append(fact)
        self.result['text'] = json.dumps(parsed); self.proposal['dimensions_mm']['bore'] = 200
        self.proposal['evidence'].append(copy.deepcopy(next(e for e in self.proposal['evidence'] if e['dimension']=='bore')))
        self.save(); self.assertFalse(self.check())

    def test_consumer_retains_receipt_requirement(self):
        dimensions, binding = bound_facts(self.row, self.proposal, self.root, [])
        self.assertEqual(dimensions, {})
        self.assertEqual(binding['reason'], 'Selected variant lacks bound evidence')

    def test_consumer_accepts_only_original_source_facts(self):
        receipts = json.loads((CATALOG / 'receipts.json').read_text())['records']
        dimensions, binding = bound_facts(self.row, self.proposal, self.root, receipts)
        self.assertEqual(dimensions['bore'], 2)
        self.assertNotIn('unit_mass_g', dimensions)
        self.assertNotIn('reason', binding)

    def test_consumer_rejects_wrong_receipt_url(self):
        receipts = json.loads((CATALOG / 'receipts.json').read_text())['records']
        for receipt in receipts: receipt['source_url'] = 'https://wrong.example/'
        dimensions, _ = bound_facts(self.row, self.proposal, self.root, receipts)
        self.assertEqual(dimensions, {})

    def test_transcript_path_escape(self):
        p = self.root / 'call_000/response.json'; original = p.read_bytes(); p.unlink()
        with tempfile.TemporaryDirectory() as t:
            target = Path(t) / 'response.json'; target.write_bytes(original); p.symlink_to(target)
            self.assertFalse(self.check())

if __name__ == '__main__':
    unittest.main(verbosity=2)
