import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from outcome_policy import project

class OutcomePolicyTests(unittest.TestCase):
    def base(self):
        profile=dict(maximum_points=100.,criteria={'HC-05':{'weight':6.2},'MF-01':{'weight':10.,'score_rule':'occurrence'},'OTHER':{'weight':83.8}})
        rows=[dict(id=k,status='DECIDED',verdict='YES',evidence={'bound':True}) for k in profile['criteria']]
        rows[1].update(points=10.,partial_credit={'passed':2,'total':2,'unresolved':0})
        return dict(status='COMPLETE',expected_obligations=['job'],checked_obligations=['job'],complete_coverage=True,results=[dict(id='job',status='DECIDED',verdict='YES')]),dict(status='COMPLETE',criteria=rows),profile
    def partial(self,row):return row.get('points')
    def test_complete_result_unchanged_and_no_input_mutation(self):
        raw,r,p=self.base();before=copy.deepcopy((raw,r,p));v=project(raw,r,p,self.partial)
        self.assertEqual((raw,r,p),before);self.assertEqual(v['score'],100.);self.assertTrue(v['evaluation_complete'])
    def test_invalid_input_overall_zero_not_strength_failure(self):
        raw,r,p=self.base();raw.update(status='REJECTED_INPUT',reason='Missing required receiver IDs')
        v=project(raw,r,p,self.partial);self.assertEqual(v['score'],0.)
        self.assertEqual(v['status'],'SCORED_INVALID_SUBMISSION');self.assertIsNone(v['criteria'][0]['physical_strength_verdict'])
        self.assertIn('receiver IDs',v['criteria'][0]['zero_or_partial_reason'])
    def test_evaluator_error_zero_preserves_known_credit(self):
        raw,r,p=self.base();r['criteria'][0].update(status='EVALUATOR_ERROR',verdict=None,evidence={'reason':'Extractor failed'})
        v=project(raw,r,p,self.partial);self.assertAlmostEqual(v['score'],93.8);self.assertFalse(v['evaluation_complete'])
        self.assertIsNone(v['criteria'][0]['physical_strength_verdict'])
    def test_partial_unknown_occurrences_zero_without_discarding_passes(self):
        raw,r,p=self.base();r['criteria'][1].update(status='EVALUATOR_ERROR',verdict=None,points=None,partial_credit={'passed':1,'total':3,'unresolved':2})
        v=project(raw,r,p,self.partial);self.assertAlmostEqual(v['criteria'][1]['points'],10/3)
        self.assertFalse(v['evaluation_complete']);self.assertEqual(v['criteria'][1]['evaluation_verdict'],None)
    def test_verified_no_not_confused_with_evaluator_error(self):
        raw,r,p=self.base();r['criteria'][0]['verdict']='NO';v=project(raw,r,p,self.partial)
        self.assertEqual(v['criteria'][0]['physical_strength_verdict'],'NO');self.assertEqual(v['criteria'][0]['basis'],'VERIFIED_RESULT')
    def test_existing_assembly_policy_preserves_unmeasured_strength(self):
        raw,r,p=self.base();r['criteria'][0].update(verdict='NO',decision_basis='BENCHMARK_POLICY',physical_strength_verdict=None,fem_execution='NOT_RUN_ASSEMBLY_FAILURE')
        v=project(raw,r,p,self.partial);self.assertIsNone(v['criteria'][0]['physical_strength_verdict'])
        self.assertEqual(v['criteria'][0]['basis'],'POLICY_ZERO_ASSEMBLY_FAILURE')
    def test_missing_criterion_zero_explained(self):
        raw,r,p=self.base();r['criteria']=r['criteria'][1:];v=project(raw,r,p,self.partial)
        self.assertAlmostEqual(v['score'],93.8);self.assertFalse(v['evaluation_complete'])
    def test_duplicate_or_unknown_criterion_rejected(self):
        raw,r,p=self.base();r['criteria'].append(r['criteria'][0])
        with self.assertRaises(ValueError):project(raw,r,p,self.partial)
    def test_missing_objective_is_reasoned_zero(self):
        raw,r,p=self.base();p['criteria']['SO-MASS']=p['criteria'].pop('OTHER');r['criteria'][2].update(id='SO-MASS',points=None)
        v=project(raw,r,p,self.partial);self.assertEqual(v['criteria'][2]['points'],0.)
    def test_false_coverage_certificate_cannot_stop_early(self):
        raw,r,p=self.base();raw['complete_coverage']=False
        self.assertFalse(project(raw,r,p,self.partial)['evaluation_complete'])
    def test_policy_number_alone_cannot_satisfy_complete_stop_condition(self):
        raw,r,p=self.base();raw['results'][0].update(status='EVALUATOR_ERROR',verdict=None)
        v=project(raw,r,p,self.partial);self.assertTrue(v['score_complete']);self.assertFalse(v['evaluation_complete'])

if __name__=='__main__':unittest.main()
