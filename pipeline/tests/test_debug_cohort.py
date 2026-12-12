import copy
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from mechascent.config import ROOT, load
from mechascent.files import tree, digest, write
from mechascent.release import imports, verify
from mechascent.harness import evaluate, compact_result
from mechascent.harness_interpretation import deterministic_proposals, normalize
imports()
from registry import CRITERIA
from design_blocked_policy import resolve, POLICY
from partial_credit import certificate, validate


def failure_jobs():
    support = dict(status='DECIDED',verdict='NO',evidence=dict(reason='Measured material collision', queries=[]))
    trans = dict(status='EVALUATOR_ERROR',verdict=None,evidence=dict(category='PIPELINE_GAP', evidence=dict(reason='Complete independently measured support matrix unavailable')))
    fem = dict(status='EVALUATOR_ERROR',verdict=None,evidence=dict(category='PIPELINE_GAP', evidence=dict(reason='FEM prerequisites were not completely evaluated',prerequisites=[dict(id='bearing_support'),dict(id='transmission')])))
    metrics = dict(status='EVALUATOR_ERROR',verdict=None,evidence=dict(category='PIPELINE_GAP',evidence=dict(inertia_result=dict(status='UNRESOLVED',evidence=dict(reason='Independent prerequisite certificate unavailable',missing=['transmission'])))))
    return dict(bearing_support=support,transmission=trans,all_component_static_strength=fem,metrics=metrics)


def rows():
    result=[]
    for k,dep in [('HC-02','transmission'),('HC-05','all_component_static_strength'),('FR-03','output_motion'),('FR-04','stationary'),('FR-02','functional_stages'),('SO-INERTIA',None)]:
        r=dict(id=k,status='EVALUATOR_ERROR',verdict=None,evidence=dict(incomplete=[dep] if dep else []))
        if k=='FR-02':
            cert=certificate(k,[dict(instance='a',verdict='YES',evidence={'query':True}),dict(instance='b',verdict=None,evidence={'reason':'network unavailable'})],'1'*64)
            r.update(partial_credit=cert,points=cert['points'],points_bounds=cert['points_bounds'],score_status='UNRESOLVED')
        result.append(r)
    return result


class DependencyPolicyTests(unittest.TestCase):
    def test_exact_design_failure_chain_resolves_without_physical_invention(self):
        original=rows();jobs=failure_jobs();snapshot=copy.deepcopy((original,jobs));result=resolve(original,jobs)
        self.assertEqual((original,jobs),snapshot)
        self.assertTrue(all(r['status']=='DECIDED' and r['physical_verdict'] is None for r in result))
        self.assertEqual(next(r for r in result if r['id']=='HC-05')['strength_report']['stress'],None)
        partial=next(r for r in result if r['id']=='FR-02')
        self.assertEqual(validate(partial),4.3)
        self.assertEqual(partial['partial_credit']['expected_instances'],['a','b'])
        self.assertEqual(partial['measurement_coverage']['unmeasured_units'],1)
    def test_no_failure_witness_means_no_policy_zero(self):
        for change in ['absent','yes','gap','exception','complete_matrix']:
            jobs=failure_jobs()
            if change=='absent':jobs.pop('bearing_support')
            if change=='yes':jobs['bearing_support']['verdict']='YES'
            if change=='gap':jobs['bearing_support']['status']='EVALUATOR_ERROR'
            if change=='exception':jobs['bearing_support']['error']='ValueError'
            if change=='complete_matrix':jobs['bearing_support']['evidence']['matrix']={'bodies':['a']}
            with self.subTest(change=change):self.assertEqual(resolve(rows(),jobs),rows())
    def test_unrelated_errors_and_unknown_reason_not_hidden(self):
        jobs=failure_jobs();jobs['transmission']['error']='ValueError'
        changed=resolve(rows(),jobs)
        self.assertEqual(next(r for r in changed if r['id']=='HC-02')['status'],'EVALUATOR_ERROR')
        jobs=failure_jobs();jobs['transmission']['evidence']['evidence']['reason']='Unsupported legitimate geometry'
        self.assertEqual(next(r for r in resolve(rows(),jobs) if r['id']=='HC-02')['status'],'EVALUATOR_ERROR')
        original=rows();original[2]['evidence']['incomplete'].append('output_inserts')
        self.assertEqual(resolve(original,failure_jobs())[2],original[2])
    def test_decided_positive_and_negative_results_remain_exact(self):
        original=[dict(id=k,status='DECIDED',verdict=v,points=1,evidence={'actual':True}) for k,v in [('HC-05','YES'),('HC-02','NO')]]
        self.assertEqual(resolve(original,failure_jobs()),original)
    def test_fem_unexplained_prerequisite_stays_error(self):
        jobs=failure_jobs();jobs['all_component_static_strength']['evidence']['evidence']['prerequisites'].append({'id':'inventory'})
        self.assertEqual(next(r for r in resolve(rows(),jobs) if r['id']=='HC-05')['status'],'EVALUATOR_ERROR')
    def test_partial_population_corruption_rejected(self):
        original=rows();original[4]['partial_credit']['total']=3
        with self.assertRaises(ValueError):resolve(original,failure_jobs())


class FastPathTests(unittest.TestCase):
    def test_complete_and_rejected_use_zero_api_calls(self):
        for terminal in ['COMPLETE','REJECTED_INPUT']:
            with self.subTest(terminal=terminal), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);source=root/'source';source.mkdir();(source/'note.txt').write_text('immutable')
                config=load(ROOT/'config/agent-led-048.json');config['deterministic_first']=True
                used=[]
                def backend(src,case,folder,name,args,deadline):
                    used.append(name)
                    if name=='prepare_checks':raw=dict(status='READY' if terminal=='COMPLETE' else terminal,issues=[{'reason':'invalid source'}])
                    else:raw=dict(status='COMPLETE',benchmark_report=dict(status='COMPLETE',score=100.,feasible=True,criteria=[dict(id=k,status='DECIDED',verdict='YES',evidence={'fixture':True}) for k in CRITERIA]))
                    raw['binding']=dict(inputs=tree(src),release=verify(),tool=name,arguments_sha256=digest(args));return raw
                class API:
                    def request(self,*a,**k):raise AssertionError('Unnecessary evaluator call')
                with patch('mechascent.harness_engine.dispatch',backend):result=evaluate(source,root/'result',config,API(),{})
                self.assertEqual(result['paid_calls'],0);self.assertEqual(result['status'],terminal)
                self.assertEqual(used,['prepare_checks','run_checks'] if terminal=='COMPLETE' else ['prepare_checks'])
    def test_compact_summary_keeps_full_evidence_out_of_prompt(self):
        raw=dict(status='EVALUATOR_ERROR',results=[dict(id='x',status='DECIDED',evidence={'huge':'x'*1000000})],benchmark_report={'status':'COMPLETE','score':0,'criteria':[]})
        summary=compact_result(raw)
        self.assertLess(len(json.dumps(summary)),1000);self.assertEqual(len(raw['results'][0]['evidence']['huge']),1000000)
    def test_existing_semantic_rules_are_applied_without_guessing(self):
        from test_harness import motor_docs
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            for n,d in motor_docs().items():write(path/n,d)
            before=tree(path);p=deterministic_proposals(path);self.assertEqual(len(p),3)
            normalize(motor_docs(),p);self.assertEqual(tree(path),before)
            d=motor_docs();d['design_manifest.json']['motor']['model']='different'
            write(path/'design_manifest.json',d['design_manifest.json']);self.assertEqual(deterministic_proposals(path),[])


if __name__=='__main__':unittest.main()

class RejectionCoverageTests(unittest.TestCase):
    def test_rejected_benchmark_rows_do_not_invent_measurements(self):
        from mechascent.harness import report_from_raw
        from mechascent.release import imports
        imports()
        from registry import CRITERIA
        raw={'status':'REJECTED_INPUT','issues':[{'reason':'missing required file'}]}
        r=report_from_raw(raw,CRITERIA)
        self.assertEqual(r['score'],0)
        self.assertEqual(len(r['benchmark_decisions']),17)
        self.assertEqual(sum(x['weight'] for x in r['benchmark_decisions']),100)
        self.assertTrue(all(x['status']=='DECIDED' and x['measured'] is False for x in r['benchmark_decisions']))
        self.assertTrue(all(x['status']=='NOT_EVALUATED' for x in r['criteria']))
        self.assertFalse(r['coverage']['criterion_decisions_complete'])
        self.assertEqual(r['benchmark_coverage']['unresolved_criteria'],[])

    def test_error_has_no_policy_coverage(self):
        from mechascent.harness import report_from_raw
        r=report_from_raw({'status':'EVALUATOR_ERROR','reason':'worker crashed'}, {'HC-05':{'weight':6.2}})
        self.assertIsNone(r['score'])
        self.assertNotIn('benchmark_decisions',r)
