"""Offline orchestration checks only: no CAD fixture, native solve or API call."""
import ast
import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'pipeline'))
spec = importlib.util.spec_from_file_location('handoff_supervise', ROOT/'tools/supervise.py')
wrapper = importlib.util.module_from_spec(spec); spec.loader.exec_module(wrapper)
from mechascent.config import load, validate
from mechascent.files import tree, digest
from mechascent.agent.providers import configure_designer_endpoint, BASES
from mechascent.agent.common import Cancelled
from mechascent.budget import BudgetLedger, AccountingFault


class HandoffTests(unittest.TestCase):
    def test_exact_snapshot(self):
        actual = tree(ROOT/'pipeline')
        self.assertEqual(len(actual), 903)
        self.assertEqual(digest(actual), '2034db2c1529d091fcf7475451e7e6b75e5ac1177125fa27378bf68fefdd1499')
        self.assertEqual(actual, json.loads((ROOT/'provenance/package_manifest.json').read_text()))

    def test_both_configs(self):
        for provider in ('qwen', 'deepseek'):
            c = load(ROOT/f'configs/{provider}.example.json')
            self.assertEqual(c['revisions']+1, 5)
            self.assertEqual(c['designer']['provider'], provider)
            self.assertEqual(set(c['provider_caps_usd']), {'openai', provider})
            self.assertEqual(c['evaluator']['model'], 'gpt-6-astra')

    def test_all_exported_example_configs(self):
        for path in (ROOT/'configs').glob('*.example.json'):
            if path.name in ('runtime.example.json','authorization.example.json'):continue
            cfg=load(path)
            self.assertEqual(cfg['revisions'],4)
            self.assertEqual(cfg['release_sha256'],'07aa6cd612bb5d80d2681df68e036980352dadcf8eebc302ddf584aa80941166')

    def test_native_provider_endpoints(self):
        wrapper.configure_endpoint('openai','https://api.openai.com/v1')
        wrapper.configure_endpoint('claude','https://api.anthropic.com/v1')
        for provider,url in [('openai','https://example.com/v1'),('claude','http://api.anthropic.com/v1')]:
            with self.assertRaises(ValueError):wrapper.configure_endpoint(provider,url)

    def test_official_qwen_endpoint(self):
        configure_designer_endpoint('qwen', 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1')
        self.assertEqual(BASES['qwen'], 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1')

    def test_endpoint_rejections(self):
        for endpoint in ('http://dashscope.aliyuncs.com/compatible-mode/v1',
                         'https://example.com/compatible-mode/v1',
                         'https://user:password@dashscope.aliyuncs.com/compatible-mode/v1'):
            with self.assertRaises(ValueError): configure_designer_endpoint('qwen', endpoint)

    def review(self):
        return dict(accepted_report='report', open_disputes=[], criterion_review=[dict(
            id=str(i), cause_classification='DESIGN_FAULT', credit_consequence='Existing rubric zero') for i in range(17)])

    def report(self):
        return dict(score_projection=dict(criteria=[dict(fully_resolved=True) for _ in range(17)]))

    def test_resolved_no_may_release(self):
        wrapper.strict_reviews([self.review()], lambda p: self.report())

    def test_unresolved_holds(self):
        r=self.report(); r['score_projection']['criteria'][3]['fully_resolved']=False
        with self.assertRaises(ValueError): wrapper.strict_reviews([self.review()], lambda p:r)

    def test_dispute_holds(self):
        r=self.review();r['open_disputes']=['SO-MASS']
        with self.assertRaises(ValueError): wrapper.strict_reviews([r], lambda p:self.report())

    def test_unknown_cause_holds(self):
        r=self.review();r['criterion_review'][2]['cause_classification']='UNKNOWN'
        with self.assertRaises(ValueError): wrapper.strict_reviews([r], lambda p:self.report())

    def test_no_credit_consequence_holds(self):
        r=self.review();r['criterion_review'][2]['credit_consequence']=''
        with self.assertRaises(ValueError): wrapper.strict_reviews([r], lambda p:self.report())

    def test_claim_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'claim.json';wrapper.immutable(p, {'attempt':0})
            with self.assertRaises(FileExistsError):wrapper.immutable(p, {'attempt':1})
            self.assertEqual(json.loads(p.read_text()), {'attempt':0})

    def test_queue_records_cancel_without_dispatch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cancel=threading.Event();cancel.set();calls=[]
            fn=wrapper.run_locked(lambda:calls.append(1),root,root/'queue.json',cancel)
            with self.assertRaises(Cancelled):fn()
            self.assertFalse(calls)
            self.assertEqual(json.loads((root/'queue.json').read_text())['status'],'STOPPED')

    def test_queue_forwards_result(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fn=wrapper.run_locked(lambda x:x+1,root,root/'queue.json',threading.Event())
            self.assertEqual(fn(7),8)
            self.assertEqual(json.loads((root/'queue.json').read_text())['status'],'FINISHED')

    def test_separate_provider_ledgers_preserve_policies(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for provider in ('qwen','deepseek'):
                BudgetLedger(root/f'ledger-{provider}.sqlite3',{'openai':2,provider:3})
            with self.assertRaises(AccountingFault):
                BudgetLedger(root/'ledger-qwen.sqlite3', {'openai':2,'deepseek':3})

    def test_source_mismatch_rejected_before_import(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source';(source/'mechascent').mkdir(parents=True)
            sentinel=root/'EXECUTED'
            (source/'mechascent/__init__.py').write_text('from pathlib import Path\nPath('+repr(str(sentinel))+').touch()\n')
            (root/'manifest.json').write_text('{}')
            out=subprocess.run([sys.executable,'-B',str(ROOT/'tools/supervise.py'),'check','--source',str(source),
                '--manifest',str(root/'manifest.json'),'--config','missing','--runtime','missing',
                '--campaign',str(root/'campaign'),'--experiment','301','--designer-base','https://api.deepseek.com/v1'],capture_output=True,text=True)
            self.assertNotEqual(out.returncode,0);self.assertFalse(sentinel.exists())
            self.assertIn('Whole-package manifest mismatch',out.stderr)

    def test_owner_example_is_not_approved(self):
        self.assertIs(json.loads((ROOT/'configs/authorization.example.json').read_text())['approved'],False)

    def test_all_python_parses(self):
        paths=list(ROOT.rglob('*.py'))
        for p in paths:ast.parse(p.read_text(),filename=str(p))
        self.assertGreaterEqual(len(paths),530)


if __name__ == '__main__': unittest.main()
