"""Run in the isolated CAD runtime: the real worker -> FEM binding boundary."""
import hashlib,tempfile,unittest
from pathlib import Path
from worker import code_binding,development_binding
from fem_adapter import verify_bindings
from resume_binding import catalog_jobs


class DevelopmentBindingTests(unittest.TestCase):
    def test_actual_worker_namespaces_satisfy_real_fem_admission(self):
        binding=code_binding();root=Path(__file__).resolve().parents[1]
        self.assertTrue(binding)
        self.assertTrue(all((root/name).is_file() for name in binding))
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp);(source/'source.txt').write_text('unchanged')
            verify_bindings(dict(source=source,compiled=dict(input_hashes={'source.txt':hashlib.sha256(b'unchanged').hexdigest()}),code_binding=binding))
        self.assertIn('source_product.py',development_binding())
        self.assertNotIn('development_supervisor/source_product.py',binding)
    def test_auxiliary_consumer_changes_prevent_reuse(self):
        prior=dict(status='EVALUATOR_ERROR',scope='benchmark',code_binding={},input_hashes={},legacy_binding={},source_unchanged=True,
                   expected_obligations=['catalog'],results=[dict(id='catalog')],development_supervisor_binding={'proof.py':'old'})
        compiled=dict(status='READY',input_hashes={},jobs=[dict(id='catalog',method='catalog')])
        with self.assertRaises(ValueError):catalog_jobs(prior,compiled,{}, {},'benchmark',{'proof.py':'new'})
        self.assertEqual(catalog_jobs(prior,compiled,{}, {},'benchmark',{'proof.py':'old'}),['catalog'])
