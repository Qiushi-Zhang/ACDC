"""Offline refusals/bindings for actual pending dossiers; no CAD/API/regrade."""
import ast
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import prepare_pending as prep
sys.path.insert(0,str(prep.RUNTIME))
from protocol_v3 import ProtocolError, select_jobs
from selective_worker import validate_reuse
import runner


class PendingPreparationTests(unittest.TestCase):
    def test_other_experiment_refused_before_work(self):
        for experiment in (207,209,211):
            with self.assertRaisesRegex(ValueError,'Only the two root-reviewed'):
                prep.prepare(experiment)

    def test_duplicate_dossier_refused_without_mutation(self):
        for experiment in (208,210):
            path=prep.T/f'reviews/{experiment}/D0/mass_preparation175'
            before=prep.tree(path)
            result=subprocess.run([sys.executable,'-B',str(prep.HERE/'prepare_pending.py'),'--experiment',str(experiment)],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('Pending dossier already exists',result.stderr)
            self.assertEqual(before,prep.tree(path))

    def test_pending_outer_cannot_enter_runner(self):
        for experiment in (208,210):
            path=prep.T/f'reviews/{experiment}/D0/mass_preparation175/pending_outer_plan.json'
            with self.assertRaisesRegex(ProtocolError,'Unknown execution scope'):
                runner.validate(path,prep.sha(path))

    def test_pending_dependency_worksheet_refused(self):
        for experiment in (208,210):
            path=prep.T/f'reviews/{experiment}/D0/mass_preparation175'
            plan=prep.read(path/'selective_plan.json');manifest=prep.read(path/'job_selection_manifest.json')
            with self.assertRaisesRegex(ProtocolError,'Reuse not established'):
                validate_reuse(plan,manifest,prep.read(path/'compatibility_review_worksheet.json'),prep.verify_artifact)

    def test_actual_job_population_and_every_bound_artifact(self):
        for experiment,total in ((208,107),(210,53)):
            path=prep.T/f'reviews/{experiment}/D0/mass_preparation175'
            audit=prep.read(path/'preparation_audit.json')
            for artifact,expected in audit['artifact_hashes'].items():
                self.assertTrue(prep.verify_artifact(artifact,expected))
            compiled=prep.read(path/'compiled_original_jobs.json')
            plan=prep.read(path/'selective_plan.json')
            engine=prep.read(prep.T/f'experiments/{experiment}/D0/evaluations/D0/engineering_report.json')
            manifest=select_jobs(plan,compiled['jobs'],engine)
            self.assertEqual(manifest,prep.read(path/'job_selection_manifest.json'))
            self.assertEqual(len(compiled['jobs']),total)
            self.assertEqual(manifest['selected_jobs'],['metrics'])
            self.assertEqual(len(manifest['reused_jobs']),total-1)
            self.assertEqual(len(plan['retained_criteria']),16)

    def test_artifact_tampering_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'artifact.json';path.write_text('{}\n');old=prep.sha(path)
            path.write_text('{"different":true}\n')
            with self.assertRaisesRegex(ValueError,'Artifact changed'):
                prep.verify_artifact(path,old)

    def test_config_changes_only_release_and_keeps_original(self):
        for experiment in (208,210):
            old=prep.read(prep.T/f'preparation/{experiment}/D0/config.json');before=copy.deepcopy(old)
            candidate=prep.read(prep.T/f'reviews/{experiment}/D0/mass_preparation175/candidate_config.json')
            self.assertEqual(candidate,prep.candidate_config(old,candidate['release_sha256']))
            self.assertEqual(old,before)
            self.assertEqual({k:v for k,v in candidate.items() if k!='release_sha256'},{k:v for k,v in old.items() if k!='release_sha256'})


if __name__=='__main__':
    unittest.main(verbosity=2)
