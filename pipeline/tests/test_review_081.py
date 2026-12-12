import copy
import sys
import unittest
from unittest.mock import patch
from mechascent.config import ROOT
sys.path.insert(0, str(ROOT/'vendor/baseline'))
sys.path.insert(0, str(ROOT/'vendor/release044/evaluator/engine'))
from manufacturing_coordinates import extruder_offset, plate_points
from stationary_certificate import sufficient, METHOD, TOLERANCE


class Review081Tests(unittest.TestCase):
    def test_empty_stationary_population_leaves_legacy_path_unchanged(self):
        # The existing public schema allows an empty stationary list.
        from stationary_certificate import optional_certificate
        p=optional_certificate(None,[],'base')
        self.assertEqual(p['status'],'INCONCLUSIVE')
        self.assertFalse(sufficient(p,set(),'base'))

    def test_optional_numerical_proof_cannot_break_legacy_full_route(self):
        from stationary_certificate import optional_certificate
        with patch('stationary_certificate.certificate',side_effect=ArithmeticError('ambiguous rank')):
            p=optional_certificate(None,['ring'],'base')
        self.assertEqual(p['status'],'INCONCLUSIVE')
        self.assertFalse(sufficient(p,{'ring'},'base'))

    def test_optional_proof_does_not_swallow_coding_errors(self):
        from stationary_certificate import optional_certificate
        with patch('stationary_certificate.certificate',side_effect=RuntimeError('coding fault')):
            with self.assertRaisesRegex(RuntimeError,'coding fault'):
                optional_certificate(None,['ring'],'base')

    def test_profile_coordinates_preserve_parser_state(self):
        points = [[1, 2], [3, 4], [5, 6]]
        old = copy.deepcopy(points)
        for raw, expected in [('0x0', old), ('0x2', [[1,4],[3,6],[5,8]]), ('-3x-2', [[-2,0],[0,2],[2,4]])]:
            self.assertEqual(plate_points(points, extruder_offset({'extruder_offset':[raw]})), expected)
            self.assertEqual(points, old)

    def test_invalid_coordinates_are_errors(self):
        for raw in [[], ['0x0','1x1'], ['nanx0'], ['0xinf'], ['0'], ['0x1x2'], '0x2', [0]]:
            with self.assertRaises((ValueError, TypeError)):
                extruder_offset({'extruder_offset':raw})

    def proof(self):
        return dict(method=METHOD, status='SUFFICIENT', tolerance=TOLERANCE, ground='base',
                    queries=[dict(a='ring', reference='base', verdict='YES', residuals=[0.]*6)])

    def test_stationary_coverage_and_residuals_fail_closed(self):
        p=self.proof();self.assertTrue(sufficient(p, {'ring'}, 'base'))
        self.assertFalse(sufficient(p, {'ring','other'}, 'base'))
        self.assertFalse(sufficient(p, set(), 'base'))
        self.assertFalse(sufficient(p, {'ring'}, 'other'))
        for value in [float('nan'), float('inf'), -1, 1e-6]:
            q=self.proof();q['queries'][0]['residuals'][2]=value
            self.assertFalse(sufficient(q, {'ring'}, 'base'))
        q=self.proof();q['queries']*=2
        self.assertFalse(sufficient(q, {'ring'}, 'base'))
        q=self.proof();q['status']='INCONCLUSIVE'
        self.assertFalse(sufficient(q, {'ring'}, 'base'))

    def test_sourcing_authority_and_tolerance_preserved(self):
        # This is a contract guard, not evidence that a model follows the brief.
        brief=(ROOT/'mechascent/sourcing_brief.txt').read_text()
        for required in ['0.05 mm', 'maximum is an upper bound, NOT an exact target',
                         'submit UNVERIFIED', 'It will not parse quoted supplier fields or overrule your product judgment']:
            self.assertIn(required, brief)

    def test_stationary_pass_feedback_does_not_blame_other_clamps(self):
        from mechascent.feedback import make
        proof=dict(self.proof(), limitation='Nominal subset only')
        criterion=dict(id='FR-04',status='DECIDED',verdict='YES',points=7.65,
                       evidence=dict(obligations=['stationary','mount:base'],details={'stationary_certificate':proof}))
        report=dict(status='COMPLETE',criteria=[criterion],score=7.65,feasible=False)
        row=make(report,{'results':[]})['criteria'][0]
        self.assertEqual(row['outcome_kind'],'PASS')
        self.assertEqual(row['stationary_restraint']['queries'],proof['queries'])
        self.assertNotIn('failed_clamp_bindings',row)
        self.assertTrue(any('Other bearing/contact failures remain separate' in str(x) for x in row['facts']))
