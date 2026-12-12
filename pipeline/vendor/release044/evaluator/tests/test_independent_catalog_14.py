import sys,unittest
from pathlib import Path
from unittest.mock import patch
R=Path(__file__).resolve().parents[1];sys.path[:0]=[str(R/'engine'),str(R/'tests')]
import benchmark_catalog
import test_catalog_full_format_3 as fixtures

class IndependentCatalog(unittest.TestCase):
    def result(self,extra,subtype='single_row_deep_groove',inventory_error=False):
        real=benchmark_catalog.evaluate
        def injected(ctx,args):
            ctx['job_results'].update(extra)
            if inventory_error:ctx['job_results']['inventory']['status']='EVALUATOR_ERROR'
            return real(ctx,args)
        with patch.object(benchmark_catalog,'evaluate',injected):
            return fixtures.Bearing().consumer(subtype)
    def test_transmission_gap_does_not_suppress_catalog(self):
        self.assertEqual(self.result({'transmission':dict(status='EVALUATOR_ERROR',method='transmission')})['verdict'],'YES')
    def test_assembly_gap_does_not_suppress_catalog(self):
        self.assertEqual(self.result({'assembly':dict(status='EVALUATOR_ERROR',method='assembly_translation')})['verdict'],'YES')
    def test_failed_or_incomplete_bearing_does_not_suppress_catalog(self):
        for status in ('DECIDED','EVALUATOR_ERROR'):
            self.assertEqual(self.result({'bearing':dict(status=status,method='bearing_support',verdict='NO' if status=='DECIDED' else None)})['verdict'],'YES')
    def test_arbitrary_unrelated_obligation_name_cannot_gate_catalog(self):
        self.assertEqual(self.result({'unseen_job':dict(status='EVALUATOR_ERROR',method='unseen_method')})['verdict'],'YES')
    def test_fem_gap_still_independent(self):
        self.assertEqual(self.result({'strength':dict(status='EVALUATOR_ERROR',method='all_component_static_strength')})['verdict'],'YES')
    def test_catalog_own_measured_mismatch_still_fails(self):
        self.assertEqual(self.result({'transmission':dict(status='EVALUATOR_ERROR',method='transmission')},'crossed_roller')['verdict'],'NO')
    def test_missing_subtype_remains_unverified(self):
        r=self.result({'transmission':dict(status='EVALUATOR_ERROR',method='transmission')},'radial')
        self.assertIsNone(r['verdict']);self.assertTrue(r['evidence']['gaps'])
    def test_missing_inventory_cannot_be_invented(self):
        r=self.result({},inventory_error=True)
        self.assertIsNone(r['verdict']);self.assertEqual(r['evidence']['reason'],'Measured inventory unavailable')

if __name__=='__main__':unittest.main()
