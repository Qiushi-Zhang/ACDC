import unittest
from decimal import Decimal

from mechascent.api import ceiling, cost
from mechascent.config import ROOT, load, models, select
from mechascent.agent.providers import Adapter


class SonnetSelectionTests(unittest.TestCase):
    def test_fresh_six_design_config_changes_only_designer_identity(self):
        original = load(ROOT / 'config/experiment.example.json')
        selected = select(original, 'designer', 'claude-sonnet-5-5', 'medium')
        actual = load(ROOT / 'config/sonnet-medium-046.json')
        actual['name'] = original['name']
        self.assertEqual(actual, selected)
        self.assertEqual(actual['revisions'] + 1, 6)
        self.assertEqual(actual['evaluator'], original['evaluator'])

    def test_native_medium_payload_with_one_hour_cache(self):
        c = load(ROOT / 'config/sonnet-medium-046.json')['designer']
        path, body = Adapter('claude', c['model'], 'test-only', 'system',
                             'task', [], c['reasoning']).payload(c['max_output_tokens'])
        self.assertEqual(path, '/messages')
        self.assertEqual(body['model'], 'claude-sonnet-5-5')
        self.assertEqual(body['thinking'], {'type': 'adaptive'})
        self.assertEqual(body['output_config'], {'effort': 'medium'})
        self.assertEqual(body['cache_control']['ttl'], '1h')
        self.assertFalse({'temperature', 'top_p', 'top_k'} & body.keys())

    def test_actual_prices_and_conservative_mixed_cache_reservation(self):
        model = 'claude-sonnet-5-5'
        self.assertEqual(cost(model, {'input': 100000, 'output': 10000}), Decimal('.3'))
        self.assertEqual(cost(model, {'input': 100000, 'output': 10000,
                                     'cached_input': 40000, 'cache_write_input': 20000}), Decimal('.264'))
        self.assertEqual(ceiling(model, 100000, 10000), Decimal('.5'))
        # No long-context uplift, including close to the actual context ceiling.
        for count in (100000, 300000, 990000):
            for cached, written in ((0, 0), (count, 0), (0, count), (count // 2, count // 2)):
                measured = cost(model, {'input': count, 'output': 10000,
                                       'cached_input': cached, 'cache_write_input': written})
                self.assertGreaterEqual(ceiling(model, count, 10000), measured)
        with self.assertRaises(ValueError):
            ceiling(model, 990001, 10000)


if __name__ == '__main__':
    unittest.main()
