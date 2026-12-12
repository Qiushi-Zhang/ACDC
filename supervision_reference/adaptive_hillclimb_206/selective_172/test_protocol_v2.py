"""Inert protocol objects only; no CAD fixture, evaluation or paid call."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode=True
W=Path(__file__).resolve().parents[2]
SOURCE=W/'RSS-pre-exp-supervised-206-n'
sys.path.insert(0,str(SOURCE))
from mechascent.rss_scoring import project
from mechascent.agent_sourcing import decision as agent_decision
sys.path.insert(0,str(SOURCE/'vendor/release044/evaluator/engine'))
from sourcing_credit import certificate as sourcing_certificate
import protocol_v2 as p


def clone(x):return copy.deepcopy(x)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.profile=json.loads((SOURCE/'designer_packet/criteria.json').read_text())
        self.inputs={'protocol-only-object':'a'*64}
        self.old={'package_sha256':'b'*64,'release':{'id':'protocol-old','sha256':'c'*64},'input_hashes':self.inputs}
        self.new={'package_sha256':'d'*64,'release':{'id':'protocol-new','sha256':'e'*64},'input_hashes':self.inputs}
        self.raw={'status':'EVALUATOR_ERROR','score':None,'feasible':None,'coverage':{},'elapsed_seconds':1.,'paid_calls':None,
                  'release':clone(self.old['release']),'input_hashes':clone(self.inputs),
                  'criteria':[{'id':key,'status':'DECIDED','verdict':'YES','points':rule['weight'],
                               'evidence':{'protocol_only':True}} for key,rule in self.profile['criteria'].items()]}
        self.engineering={'results':[],'protocol_only':True}

    def unresolved(self,*keys):
        raw=clone(self.raw)
        for row in raw['criteria']:
            if row['id'] in keys:
                row.update(status='EVALUATOR_ERROR',verdict=None,points=None,evidence={'error':'ProtocolOnlyGap','obligations':[]})
        return project(raw,self.profile,self.engineering)

    def attribution(self, mapping):
        return {'decisions':[171,172],'criteria':[{'id':key,'classification':'CONFIRMED_EVALUATOR_BUG',
                'reason':'Protocol-only diagnosed fault; no physical claim','evidence_hashes':{'inert-test-evidence':'f'*64},
                'producer_methods':methods} for key,methods in mapping.items()]}

    def plan(self, prior, mapping):
        return p.select_plan(prior,self.profile,self.attribution(mapping),self.old,self.new)

    def candidate(self, prior, keys, raw=None):
        candidate=clone(raw or self.raw);candidate['release']=clone(self.new['release'])
        candidate['criteria']=[r for r in candidate['criteria'] if r['id'] in keys]
        return candidate

    def merge(self, prior, mapping, candidate=None):
        plan=self.plan(prior,mapping)
        candidate=candidate or self.candidate(prior,list(mapping))
        return p.merge_reports(plan,prior,candidate,self.profile,project,self.engineering,self.engineering)

    def partial(self, verdicts):
        weight=self.profile['criteria']['MF-01']['weight'];n=len(verdicts)
        yes=verdicts.count('YES');no=verdicts.count('NO');unknown=verdicts.count(None)
        bounds=[weight*yes/n,weight*(yes+unknown)/n]
        pc={'rule':'occurrence-functional-credit-v1','population':'custom_printed_occurrences','source_sha256':'8'*64,
            'units':[{'instance':str(i),'verdict':v,'evidence':{'protocol_only':True,'identity':i}} for i,v in enumerate(verdicts)],
            'expected_instances':[str(i) for i in range(n)],'total':n,'passed':yes,'failed':no,'unresolved':unknown,
            'points':None if unknown else bounds[0],'points_bounds':bounds}
        return {'id':'MF-01','status':'DECIDED' if no or not unknown else 'EVALUATOR_ERROR','verdict':'NO' if no else None if unknown else 'YES',
                'points':pc['points'],'points_bounds':bounds,'score_status':'UNRESOLVED' if unknown else 'DECIDED',
                'partial_credit':pc,'evidence':{'protocol_only':True}}

    def partial_prior(self):
        raw=clone(self.raw);raw['criteria']=[self.partial(['YES','NO',None]) if r['id']=='MF-01' else r for r in raw['criteria']]
        return project(raw,self.profile,self.engineering)

    def test_only_unresolved_diagnosed_selected(self):
        prior=self.unresolved('HC-05','AS-01')
        plan=self.plan(prior,{'AS-01':['assembly_translation']})
        self.assertEqual(plan['selected_criteria'],['AS-01'])
        self.assertIn('HC-05',plan['retained_criteria'])

    def test_resolved_selection_forbidden_even_confirmed_bug(self):
        with self.assertRaises(p.ProtocolError):self.plan(self.unresolved('HC-05'),{'SO-MASS':['metrics']})

    def test_design_or_unknown_attribution_forbidden(self):
        for cause in ('DESIGN_FAULT','UNKNOWN_CAUSE'):
            attribution=self.attribution({'HC-05':['all_component_static_strength']})
            attribution['criteria'][0]['classification']=cause
            with self.subTest(cause=cause),self.assertRaises(p.ProtocolError):
                p.select_plan(self.unresolved('HC-05'),self.profile,attribution,self.old,self.new)

    def test_missing_decision_or_unbound_evidence_forbidden(self):
        for field,value in (('decisions',[172]),('criteria',[])):
            a=self.attribution({'HC-05':['all_component_static_strength']});a[field]=value
            with self.subTest(field=field),self.assertRaises(p.ProtocolError):
                p.select_plan(self.unresolved('HC-05'),self.profile,a,self.old,self.new)

    def test_input_or_prior_release_changes_fail(self):
        prior=self.unresolved('HC-05')
        new=clone(self.new);new['input_hashes']={'protocol-only-object':'9'*64}
        with self.assertRaises(p.ProtocolError):p.select_plan(prior,self.profile,self.attribution({'HC-05':['all_component_static_strength']}),self.old,new)
        prior['release']={'id':'changed'}
        with self.assertRaises(p.ProtocolError):self.plan(prior,{'HC-05':['all_component_static_strength']})

    def test_changed_weight_distribution_even_same_total_forbidden(self):
        profile=clone(self.profile);profile['criteria']['HC-05']['weight']+=1;profile['criteria']['AS-01']['weight']-=1
        with self.assertRaises(p.ProtocolError):p.select_plan(self.unresolved('HC-05'),profile,self.attribution({'HC-05':['all_component_static_strength']}),self.old,self.new)

    def test_duplicate_missing_nonfinite_or_bad_projection_forbidden(self):
        prior=self.unresolved('HC-05')
        variants=[]
        x=clone(prior);x['criteria'].append(clone(x['criteria'][0]));variants.append(x)
        x=clone(prior);x['criteria'].pop();variants.append(x)
        x=clone(prior);x['elapsed_seconds']=float('nan');variants.append(x)
        x=clone(prior);x['score_projection']['criteria'][0]['points']=1;variants.append(x)
        for i,bad in enumerate(variants):
            with self.subTest(i=i),self.assertRaises(p.ProtocolError):self.plan(bad,{'HC-05':['all_component_static_strength']})

    def test_nested_protected_outcomes_never_merge(self):
        for field,value in (('error_type','AccountingFault'),('type','Cancelled'),('error','IntegrityFailure'),('status','CANCELLED'),('reason','INTEGRITY_HALT changed')):
            candidate=self.candidate(self.unresolved('HC-05'),['HC-05']);candidate['criteria'][0]['evidence']['nested']={field:value}
            with self.subTest(field=field),self.assertRaises(p.ProtocolError):self.merge(self.unresolved('HC-05'),{'HC-05':['all_component_static_strength']},candidate)

    def test_job_selection_deduplicates_shared_metrics(self):
        prior=self.unresolved('SO-MASS','SO-INERTIA');plan=self.plan(prior,{'SO-MASS':['metrics'],'SO-INERTIA':['metrics']})
        jobs=[{'id':'inventory','method':'inventory','source_path':'inventory.json','arguments':{}},
              {'id':'metrics','method':'metrics','source_path':'metrics.json','arguments':{'unchanged':True}}]
        previous={'expected_obligations':['inventory','metrics'],'results':[dict(id=j['id'],method=j['method'],source_path=j['source_path'],status='EVALUATOR_ERROR') for j in jobs]}
        selected=p.select_jobs(plan,jobs,previous)
        self.assertEqual(selected['selected_jobs'],['metrics']);self.assertEqual(selected['reused_jobs'],['inventory'])
        self.assertEqual(selected['compiled_job_sha256']['metrics'],p.digest(jobs[1]))

    def test_wrong_producer_or_job_identity_fails(self):
        prior=self.unresolved('HC-05')
        with self.assertRaises(p.ProtocolError):self.plan(prior,{'HC-05':['catalog']})
        plan=self.plan(prior,{'HC-05':['all_component_static_strength']})
        jobs=[{'id':'strength','method':'all_component_static_strength','source_path':'strength.json','arguments':{}}]
        previous={'expected_obligations':['strength'],'results':[{'id':'strength','method':'all_component_static_strength','source_path':'different.json'}]}
        with self.assertRaises(p.ProtocolError):p.select_jobs(plan,jobs,previous)

    def test_resolved_sibling_and_other_unknown_retained_exactly(self):
        prior=self.unresolved('SO-INERTIA','HC-05');candidate=self.candidate(prior,['SO-INERTIA','SO-MASS'])
        next(r for r in candidate['criteria'] if r['id']=='SO-MASS')['points']=0
        accepted,audit=self.merge(prior,{'SO-INERTIA':['metrics']},candidate)
        for key in ('SO-MASS','HC-05'):
            self.assertEqual(next(r for r in accepted['criteria'] if r['id']==key),next(r for r in prior['criteria'] if r['id']==key))
            self.assertEqual(next(r for r in accepted['score_projection']['criteria'] if r['id']==key),next(r for r in prior['score_projection']['criteria'] if r['id']==key))
        self.assertEqual(audit['unresolved_criteria'],['HC-05'])
        self.assertAlmostEqual(accepted['score'],prior['score']+9.45)

    def test_merged_report_deterministic_and_inputs_unmodified(self):
        prior=self.unresolved('HC-05');saved=clone(prior)
        a,b=self.merge(prior,{'HC-05':['all_component_static_strength']})
        c,d=self.merge(prior,{'HC-05':['all_component_static_strength']})
        self.assertEqual((a,b),(c,d));self.assertEqual(prior,saved)
        self.assertEqual(a['raw_evaluation']['status'],'EVALUATOR_ERROR');self.assertIsNone(a['raw_evaluation']['score'])
        self.assertFalse(a['score_projection']['evaluation_complete'])
        self.assertEqual(a['score'],100)

    def test_partial_preserves_decided_units_and_denominator(self):
        prior=self.partial_prior();candidate=self.candidate(prior,['MF-01'])
        candidate['criteria']=[self.partial(['YES','NO','YES'])]
        candidate['criteria'][0]['partial_credit']['units'][0]['evidence']={'new_producer_evidence':True}
        accepted,audit=self.merge(prior,{'MF-01':['manufacturing']},candidate)
        row=next(r for r in accepted['criteria'] if r['id']=='MF-01');old=next(r for r in prior['criteria'] if r['id']=='MF-01')
        self.assertEqual(row['partial_credit']['units'][:2],old['partial_credit']['units'][:2])
        self.assertEqual(row['partial_credit']['total'],3);self.assertAlmostEqual(row['points'],6.3)
        self.assertEqual(audit['retained_decided_units']['MF-01'],['0','1'])

    def test_partial_known_contradiction_or_population_change_fails(self):
        prior=self.partial_prior()
        for verdicts in (['NO','NO','YES'],['YES','NO','YES','YES']):
            candidate=self.candidate(prior,['MF-01']);candidate['criteria']=[self.partial(verdicts)]
            with self.subTest(verdicts=verdicts),self.assertRaises(p.ProtocolError):self.merge(prior,{'MF-01':['manufacturing']},candidate)

    def test_partial_malformed_counts_or_source_change_fails(self):
        prior=self.partial_prior()
        for field,value in (('passed',2),('source_sha256','9'*64)):
            candidate=self.candidate(prior,['MF-01']);candidate['criteria']=[self.partial(['YES','NO',None])]
            candidate['criteria'][0]['partial_credit'][field]=value
            with self.subTest(field=field),self.assertRaises(p.ProtocolError):self.merge(prior,{'MF-01':['manufacturing']},candidate)

    def test_still_unknown_retains_verified_credit(self):
        prior=self.partial_prior();candidate=self.candidate(prior,['MF-01']);candidate['criteria']=[self.partial(['YES','NO',None])]
        accepted,_=self.merge(prior,{'MF-01':['manufacturing']},candidate)
        self.assertEqual(accepted['score'],prior['score']);self.assertEqual(accepted['score_projection']['unresolved_criteria'],['MF-01'])

    def test_repeated_selective_merge_reproduces_with_original_causes(self):
        prior=self.unresolved('HC-05','AS-01')
        first,_=self.merge(prior,{'AS-01':['assembly_translation']})
        reproduced=p.reproduce_projection(first,self.profile,project,self.engineering)
        self.assertEqual(reproduced,first)
        newest=clone(self.new);newest['package_sha256']='6'*64;newest['release']={'id':'protocol-newest','sha256':'7'*64}
        plan=p.select_plan(first,self.profile,self.attribution({'HC-05':['all_component_static_strength']}),self.new,newest)
        candidate=self.candidate(first,['HC-05']);candidate['release']=newest['release']
        second,_=p.merge_reports(plan,first,candidate,self.profile,project,self.engineering,self.engineering)
        self.assertEqual(second['score'],100)
        self.assertEqual(p.reproduce_projection(second,self.profile,project,self.engineering),second)

    def test_tampered_plan_or_prior_cannot_merge(self):
        prior=self.unresolved('HC-05');plan=self.plan(prior,{'HC-05':['all_component_static_strength']})
        plan['selected_criteria'].append('SO-MASS')
        with self.assertRaises(p.ProtocolError):p.merge_reports(plan,prior,self.candidate(prior,['HC-05']),self.profile,project,self.engineering,self.engineering)

    def test_projection_callback_is_used_and_bad_old_projection_rejected(self):
        prior=self.unresolved('HC-05');calls=[]
        def callback(report,profile,raw):calls.append(report['release']);return project(report,profile,raw)
        plan=self.plan(prior,{'HC-05':['all_component_static_strength']})
        p.merge_reports(plan,prior,self.candidate(prior,['HC-05']),self.profile,callback,self.engineering,self.engineering)
        self.assertEqual(calls,[self.old['release'],self.new['release']])
        bad=clone(prior);bad['score_projection']['criteria'][0]['causes']=[{'reason':'invented'}]
        with self.assertRaises(p.ProtocolError):self.merge(bad,{'HC-05':['all_component_static_strength']})

    def sourcing(self,complete=False,changed_known=False):
        population=[dict(id=str(i),item_id='protocol-part',members=['protocol-member-'+str(i)]) for i in range(2)]
        facts={u['id']:dict(unit=u,binding={'protocol_only':True},cad_dimensions={'diameter':1},dimensions={'diameter':1}) for u in population[:2 if complete else 1]}
        if changed_known:facts['0']['new_evidence']='different'
        evidence=dict(sourcing_population=population,units=facts)
        cert=sourcing_certificate(population,evidence)
        return dict(id='SRC-01',status='DECIDED' if complete else 'EVALUATOR_ERROR',verdict='YES' if complete else None,
                    points=cert['points'],sourcing_credit=cert,evidence={'details':dict(evidence,sourcing_credit=cert)})

    def sourcing_prior(self):
        raw=clone(self.raw);raw['criteria']=[self.sourcing() if r['id']=='SRC-01' else r for r in raw['criteria']]
        return project(raw,self.profile,self.engineering)

    def test_sourcing_full_population_and_decided_unit_preserved(self):
        prior=self.sourcing_prior();candidate=self.candidate(prior,['SRC-01']);candidate['criteria']=[self.sourcing(True)]
        accepted,audit=self.merge(prior,{'SRC-01':['catalog']},candidate)
        self.assertEqual(audit['retained_decided_units']['SRC-01'],['0'])
        self.assertEqual(accepted['score'],100)
        self.assertEqual(next(r for r in accepted['criteria'] if r['id']=='SRC-01')['sourcing_credit']['total_units'],2)

    def test_sourcing_changed_known_unit_or_forged_points_fail(self):
        prior=self.sourcing_prior();candidate=self.candidate(prior,['SRC-01']);candidate['criteria']=[self.sourcing(True,True)]
        with self.assertRaises(p.ProtocolError):self.merge(prior,{'SRC-01':['catalog']},candidate)
        candidate['criteria']=[self.sourcing()];candidate['criteria'][0]['points']=5.95
        with self.assertRaises(p.ProtocolError):self.merge(prior,{'SRC-01':['catalog']},candidate)

    def test_rehashed_plan_cannot_change_selected_semantics(self):
        prior=self.unresolved('HC-05');plan=self.plan(prior,{'HC-05':['all_component_static_strength']})
        plan['retained_criteria'].remove('SO-MASS');plan['producer_methods'].append('metrics')
        plan['plan_sha256']=p.digest({k:v for k,v in plan.items() if k!='plan_sha256'})
        with self.assertRaises(p.ProtocolError):p.merge_reports(plan,prior,self.candidate(prior,['HC-05']),self.profile,project,self.engineering,self.engineering)

    def agent_row(self,outcomes=('MATCH','UNVERIFIED')):
        population=[dict(id=str(i),item_id='protocol-part',members=['protocol-member-'+str(i)]) for i in range(len(outcomes))]
        proposals=[dict(unit=str(i),outcome=v,reason='Inert protocol-only agent judgment',evidence_ids=['protocol-source'] if v!='UNVERIFIED' else []) for i,v in enumerate(outcomes)]
        return agent_decision(population,proposals,{'protocol-source':{'status':'FETCHED','protocol_only':True}},
                              {'provider':'openai','model':'gpt-6-astra','reasoning':'high'},self.inputs,5.95)

    def agent_prior(self,outcomes=('MATCH','UNVERIFIED')):
        raw=clone(self.raw);raw['criteria']=[self.agent_row(outcomes) if r['id']=='SRC-01' else r for r in raw['criteria']]
        for row in raw['criteria']:
            if row['id']=='HC-05':row.update(status='EVALUATOR_ERROR',verdict=None,points=None)
        return project(raw,self.profile,self.engineering)

    def test_agent_authoritative_resolved_row_retained_exactly(self):
        prior=self.agent_prior();accepted,_=self.merge(prior,{'HC-05':['all_component_static_strength']})
        self.assertEqual(next(r for r in accepted['criteria'] if r['id']=='SRC-01'),next(r for r in prior['criteria'] if r['id']=='SRC-01'))
        self.assertEqual(next(r for r in accepted['score_projection']['criteria'] if r['id']=='SRC-01'),next(r for r in prior['score_projection']['criteria'] if r['id']=='SRC-01'))

    def test_agent_unverified_zero_is_resolved_not_retryable(self):
        prior=self.agent_prior(('UNVERIFIED','UNVERIFIED'))
        self.assertTrue(next(r for r in prior['score_projection']['criteria'] if r['id']=='SRC-01')['fully_resolved'])
        with self.assertRaises(p.ProtocolError):self.plan(prior,{'SRC-01':['catalog']})

    def test_pending_agent_without_certificate_accepts_new_complete_certificate(self):
        raw=clone(self.raw)
        for row in raw['criteria']:
            if row['id']=='SRC-01':row.update(status='PENDING_AGENT',verdict=None,points=None,decision_basis='AWAITING_EVALUATOR_AGENT')
        prior=project(raw,self.profile,self.engineering);candidate=self.candidate(prior,['SRC-01']);candidate['criteria']=[self.agent_row()]
        accepted,audit=self.merge(prior,{'SRC-01':['catalog']},candidate)
        self.assertEqual(audit['retained_decided_units']['SRC-01'],[])
        self.assertAlmostEqual(accepted['score'],97.025,places=12)
        self.assertEqual(accepted['score_projection']['unresolved_criteria'],[])

    def test_agent_malformed_accounting_citations_identity_and_binding_fail(self):
        for kind in ('count','item','unit','citation','model','inputs','points'):
            raw=clone(self.raw);agent=self.agent_row();credit=agent['sourcing_credit']
            if kind=='count':credit['credited_units']=2
            elif kind=='item':credit['items'][0]['total_units']=1
            elif kind=='unit':credit['units'][1]['members']=credit['units'][0]['members']
            elif kind=='citation':credit['units'][0]['source_evidence_sha256']['protocol-source']='bad'
            elif kind=='model':credit['evaluator']['model']='wrong-model'
            elif kind=='inputs':credit['input_hashes']['protocol-only-object']='9'*64
            elif kind=='points':agent['points']=5.95
            agent['evidence']['details']['sourcing_credit']=clone(credit)
            raw['criteria']=[agent if r['id']=='SRC-01' else r for r in raw['criteria']]
            prior=project(raw,self.profile,self.engineering)
            with self.subTest(kind=kind),self.assertRaises(p.ProtocolError):p._projected(prior,self.profile)

    def test_agent_known_zero_cannot_be_changed_during_unit_merge(self):
        with self.assertRaises(p.ProtocolError):p._sourcing_units(self.agent_row(('MATCH','MISMATCH')),self.agent_row(('MATCH','MATCH')),5.95,self.inputs)

    def test_agent_semantics_not_reinterpreted_by_bookkeeping(self):
        row=self.agent_row(('MISMATCH','UNVERIFIED'))
        # Reasons are preserved judgments; the validator does not parse them.
        row['sourcing_credit']['units'][0]['reason']='Agent judgment retained without supplier-text regex rejudgment'
        row['evidence']['details']['sourcing_credit']=clone(row['sourcing_credit'])
        row['evidence']['details']['failures'][0]['reason']=row['sourcing_credit']['units'][0]['reason']
        self.assertEqual(p._sourcing_validate(row,5.95,self.inputs),row['sourcing_credit'])


if __name__=='__main__':unittest.main(verbosity=2)
