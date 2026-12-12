import unittest,copy
from mechascent.release import imports
imports()
from registry import CRITERIA
from execution import criterion_report
from mechascent.agent_sourcing import mark_pending,apply
from mechascent.harness import report_from_raw
class ReportingTests(unittest.TestCase):
 def test_pending_source_preserves_known_infeasibility(self):
  rows=[dict(id=k,status='PENDING_AGENT' if k=='SRC-01' else 'DECIDED',verdict=None if k=='SRC-01' else 'NO' if k=='HC-03' else 'YES',evidence={'test':True},points=0 if k.startswith('SO-') else None) for k in CRITERIA]
  # Use explicit internal report fixture: only sourcing is incomplete.
  report=dict(status='EVALUATOR_ERROR',score=None,feasible=False,criteria=rows,errors=[dict(criterion='SRC-01',reason='pending')],known_failed_criteria=['HC-03'])
  raw=dict(status='EVALUATOR_ERROR',benchmark_report=report,results=[dict(id='catalog',status='PENDING_AGENT')])
  out=mark_pending(raw);self.assertEqual(out['status'],'AWAITING_AGENT');self.assertFalse(out['benchmark_report']['feasible'])
  final=report_from_raw(out,CRITERIA);self.assertFalse(final['feasible']);self.assertIsNone(final['score'])
 def test_unknown_is_not_feasible(self):
  raw=dict(status='EVALUATOR_ERROR',benchmark_report={'score':None,'feasible':None})
  self.assertIsNone(report_from_raw(raw,CRITERIA)['feasible'])
 def test_sourcing_merge_preserves_failure_with_independent_unknown(self):
  for previous,source_verdict,expected in [(False,'YES',False),(None,'NO',False),(None,'YES',None)]:
   rows=[dict(id=k,status='EVALUATOR_ERROR' if k=='HC-02' else 'PENDING_AGENT' if k=='SRC-01' else 'DECIDED',verdict=None if k in ('HC-02','SRC-01') else 'YES',evidence={'test':True}) for k in CRITERIA]
   raw=dict(benchmark_report=dict(status='EVALUATOR_ERROR',score=None,feasible=previous,criteria=rows,errors=[dict(criterion='HC-02',reason='unsupported geometry'),dict(criterion='SRC-01',reason='pending')]),results=[])
   source=dict(id='SRC-01',status='DECIDED',verdict=source_verdict,evidence={'details':{'validated_fixture':True}},points=0)
   out=apply(raw,source,CRITERIA)
   self.assertIs(out['benchmark_report']['feasible'],expected)
   self.assertIsNone(out['benchmark_report']['score'])
   self.assertEqual(out['benchmark_report']['errors'],[dict(criterion='HC-02',reason='unsupported geometry'),dict(criterion=None,reason='Incomplete or inconsistent checked-obligation coverage after sourcing')])
   self.assertFalse(out['benchmark_report']['complete_coverage'])
   self.assertEqual([r for r in out['benchmark_report']['criteria'] if r['id']!='SRC-01'],[r for r in rows if r['id']!='SRC-01'])
if __name__=='__main__':unittest.main()
