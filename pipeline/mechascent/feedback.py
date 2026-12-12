"""Deterministic, evidence-linked explanations. Never changes a verdict or score."""
import copy
from .files import digest

VERSION = 'criterion-feedback-v1'
ARRAY_KEYS = {'normalized_constraint_matrix', 'null_basis', 'direction', 'state',
              'body_twists', 'profile_points', 'equalities', 'unilateral_rows',
              'normal_row', 'derivative_rows', 'range_witnesses'}

def compact(value):
    """Preview only: full evidence remains available in a separately bound file."""
    if isinstance(value, dict):
        return {k:compact(v) for k,v in value.items() if k not in ARRAY_KEYS}
    if isinstance(value, list):
        if len(value)>24: return {'preview': [compact(x) for x in value[:24]], 'total':len(value), 'preview_truncated':True}
        return [compact(x) for x in value]
    return value

def certificate(criterion):
    ev=criterion.get('evidence', {})
    for _ in range(4):
        if not isinstance(ev,dict): break
        if 'unrestrained_motion_certificate' in ev:return ev['unrestrained_motion_certificate']
        ev=ev.get('evidence',{})
    return None

def make(report, raw=None):
    if report.get('score_projection',{}).get('id')=='rss-pre-exp-verified-credit-v1':
        from .rss_scoring import feedback
        return feedback(report,raw)
    raw=raw or {};jobs={j['id']:(i,j) for i,j in enumerate(raw.get('results',[]))}
    entries=[]
    projection=report.get('score_projection',{})
    projected={r['id']:r for r in projection.get('criteria',[])}
    for index,c in enumerate(report.get('criteria',[])):
        key=c['id'];status=c.get('status');verdict=c.get('verdict');cert=certificate(c)
        policy=c.get('decision_basis')=='BENCHMARK_POLICY' or cert is not None or c.get('policy_id') is not None
        unresolved=status!='DECIDED' or c.get('score_status')=='UNRESOLVED'
        kind='EVALUATOR_ERROR' if unresolved else 'POLICY_ZERO' if policy and verdict=='NO' else 'CRITERION_FAILURE' if verdict=='NO' else 'PASS'
        if report.get('status')=='REJECTED_INPUT':kind='SUBMISSION_REJECTION_POLICY_ZERO'
        profile=raw.get('benchmark_report',{}).get('scoring_profile',{}).get('criteria',{})
        earned=c.get('points')
        if earned is None and status=='DECIDED' and not unresolved:earned=0 if verdict=='NO' else profile.get(key,{}).get('weight')
        if report.get('status')=='REJECTED_INPUT':earned=0
        row=dict(criterion=key,status=status,verdict=verdict,points=earned,outcome_kind=kind,
                 criterion_pointer=f'evaluation.json#/criteria/{index}',facts=[],evidence_links=[])
        for field in ('score_status','points_bounds'):
            if field in c:row[field]=copy.deepcopy(c[field])
        if c.get('policy_id')=='registered-naming-criterion-zero-v1':
            row['outcome_kind']='SUBMISSION_NAMING_POLICY_ZERO'
            row['naming_errors']=copy.deepcopy(c['evidence']['naming_errors'])
            row['facts'].append('A submitted identifier violates the published exact vocabulary. Zero applies to this blocked criterion by submission policy; no physical failure or measurement is inferred. Correct the named field using the allowed identifiers; the evaluator does not rewrite it.')
            row['evidence_links'].append(dict(pointer=f'evaluation.json#/criteria/{index}/evidence',sha256=digest(c['evidence'])))
        if key=='SRC-01' and c.get('sourcing_credit'):
            row['sourcing_credit']=copy.deepcopy(c['sourcing_credit'])
            row['facts'].append('Sourcing credits each verified matching purchased unit; wrong units receive zero. Its contribution is 5 times the verified matching-unit fraction. Full sourcing feasibility remains separate. Unresolved entries are not verified mismatches.')
        if key=='FR-04' and verdict=='YES':
            proof=c.get('evidence',{}).get('details',{}).get('stationary_certificate',{})
            if proof.get('status')=='SUFFICIENT':
                row['stationary_restraint']={k:copy.deepcopy(proof[k]) for k in ('method','ground','queries','tolerance','limitation')}
                row['facts'].append('Stationary bodies are restrained by an independently sufficient subset of measured bilateral constraints, and external base mounting passed. Other bearing/contact failures remain separate; this does not certify rotating support, free spin or FEM strength. Full constraint matrix is in the linked bearing_support evidence.')
        pc=c.get('partial_credit')
        if pc:
            row['partial_credit']={k:pc[k] for k in ('passed','total','expected_instances','failed','unresolved','points_bounds') if k in pc}
            row['failed_occurrences']=[dict(instance=u['instance'],verdict=u['verdict'],facts=compact(u.get('evidence',{})),
                evidence_pointer=f'evaluation.json#/criteria/{index}/partial_credit/units/{i}')
                for i,u in enumerate(pc['units']) if u.get('verdict')!='YES']
        for jobid in c.get('evidence',{}).get('obligations',[]):
            # Virtual conjunctions are explained by their underlying real evidence.
            real={'mount:base':'external_mounting','mount:output':'external_mounting','stationary':'bearing_support',
                  'output_motion':'transmission','functional_stages':'transmission'}.get(jobid,jobid)
            if real not in jobs:continue
            i,j=jobs[real]
            row['evidence_links'].append(dict(obligation=jobid,job=real,sha256=digest(j),
                pointer=f'engineering_evidence.json#/results/{i}'))
            ev=j.get('evidence',{})
            if real=='bearing_support' and not ev.get('matrix'):
                gap=ev.get('evidence',{}) if ev.get('category')=='PIPELINE_GAP' else ev
                suffix='/evidence' if gap is not ev else ''
                row['support_network_gap']=dict(
                    reason=gap.get('incomplete_network_reason') or gap.get('reason') or 'Complete support network was not produced',
                    measurement_coverage_complete=False,
                    unresolved_contact_patches=copy.deepcopy(gap.get('unresolved_contact_patches',[])),
                    completed_support_queries=len(gap.get('queries',[])),
                    completed_ring_queries=len(gap.get('ring_ownership',[])),
                    pointer=f'engineering_evidence.json#/results/{i}/evidence{suffix}',
                    interpretation='Evaluator capability or evidence gap; independent local failures remain failures. Unresolved occurrence scores remain unknown; no added contact, restraint, or physical impossibility is inferred.')
            if real=='bearing_support' and verdict=='NO':
                row['support_failures']=[dict(query=q['id'],body=q['a'],reference_body=q.get('b'),
                    allowed_relative_dofs=q.get('allowed_free_dofs',[]),
                    forbidden_motion_components=sorted(q.get('unwanted_motion_witnesses',{})),
                    intended_spin_unavailable=[s for s,v in q.get('intended_rotation',{}).items() if not v.get('available')],
                    pointer=f'engineering_evidence.json#/results/{i}/evidence/queries/{n}')
                    for n,q in enumerate(ev.get('queries',[])) if q.get('verdict')=='NO']
                row['rubbing_contacts']=[dict(faces=v.get('faces'),reason=v.get('reason'),
                    pointer=f'engineering_evidence.json#/results/{i}/evidence/rubbing_contacts/{n}')
                    for n,v in enumerate(ev.get('rubbing_contacts',[]))]
                if ev.get('form_closure'):
                    row['clip_restraint']=[dict(connection=p.get('evidence',{}).get('connection'),
                        category=p['category'],verdict=p['verdict'],reason=p.get('evidence',{}).get('reason'),
                        locks=p.get('evidence',{}).get('locks') if p['verdict']=='YES' else None,
                        verified_translation_mm=p.get('evidence',{}).get('finite_motion_check',{}).get('evidence',{}).get('path_mm'),
                        pointer=f'engineering_evidence.json#/results/{i}/evidence/form_closure/{n}')
                        for n,p in enumerate(ev['form_closure'])]
                    row['facts'].append('Clip restraint uses actual contact geometry. A reported verified translation is a continuous collision-free motion against the full nominal assembly and demonstrates unwanted play; it is not merely an infinitesimal witness or a complete removal path. Installed restraint remains separate from elastic installation and strength.')
                if ev.get('matrix') and (ev.get('queries') or not ev.get('form_closure')):
                    row['facts'].append('Support combines all measured mating constraints. Named forbidden components are local infinitesimal witnesses, not a finite escape trajectory.')
                elif not ev.get('matrix'):
                    row['facts'].append('Complete support coverage was not certified. Any listed local failure is separate from unresolved support; see support_network_gap and its original evidence pointer.')
            elif real=='catalog' and verdict=='NO':
                row['source_failures']=compact(ev.get('failures',[]));row['source_gaps']=compact(ev.get('gaps',[]))
                row['facts'].append('Sourcing is checked independently of nominal mechanical support. See exact item failures; absent supplier evidence is not a fabricated physical failure.')
            elif j.get('verdict')=='NO' and real not in ('all_component_static_strength','manufacturing','bearing_support'):
                row['facts'].append(dict(obligation=jobid,evidence_preview=compact(ev)))
        if key in ('AS-01','FIT-01') and c.get('policy_id')=='uncertified-retainer-installation-zero-v1':
            rejected=c.get('evidence',{}).get('details',{}).get('retainer_installation_rejections',[])
            row['retainer_installation_rejections']=[{k:r[k] for k in ('ring','owner','connection','operation','reason','corrective_action','physical_installability_verdict')} for r in rejected]
            row['facts'].append('Required retaining-clip installation was not demonstrated in the supported nominal model. This is a mandatory benchmark rejection, not proof of physical impossibility. Final placement alone earns no installation credit.')
        if key=='HC-05':
            ev=(c.get('strength_report') or {}) if c.get('policy_id')=='registered-naming-criterion-zero-v1' else c.get('evidence',{}).get('details',{})
            row['strength']={k:ev[k] for k in ('reason_code','reason','stress_measurement','physical_strength_verdict','fem_execution') if k in ev}
            cases=ev.get('failure_evidence',{}).get('readiness',{}).get('cases',[])
            if cases:
                row['signed_readiness']=[{k:v[k] for k in ('sign','status','body_dofs','constraint_rank','nullity','load_projection_on_null','moving_bodies','anchors','meaning') if k in v} for v in cases]
                row['facts'].append('These are fixed-output FEM load-compatibility tests. A load-excited free mode prevents an accepted stress solution; an unloaded free mode alone does not. This is separate from the operating-inertia motion test; do not assume the same direction or cause.')
            if kind=='POLICY_ZERO':row['facts'].append('Zero is an explicitly labeled benchmark policy outcome. No measured stress or material overload is inferred.')
        if cert:
            row['inertia_failure']=dict(reason=cert.get('reason'),body=cert['selected_component']['body'],
                component=cert['selected_component']['component'],range=cert['selected_component']['range'],
                physical_inertia=None,interpretation=cert.get('interpretation'),
                equality_residual=cert.get('equality_residual'),unilateral_violation=cert.get('unilateral_violation'))
            row['facts'].append('Operating inertia is unavailable because the measured motion network admits the certified extra motion. This is not a stress measurement or a finite escape proof.')
        if key in ('RS-01','FR-02','FR-03','FR-04','HC-02','HC-05','SO-INERTIA') and verdict=='NO':
            invalid=[]
            for jobid,(i,j) in jobs.items():
                ev=j.get('evidence',{})
                if j.get('method')=='local_clamp' and j.get('status')=='DECIDED' and j.get('verdict')=='NO' and ev.get('failure_kind')=='DECLARED_CLAMP_CONTACT_INVALID':
                    invalid.append(dict(clamp=jobid,faces=ev['faces'],distance_mm=ev['measured_distance_mm'],
                        contact_area_mm2=ev['measured_common_area_mm2'],required_action=ev['correction_requirement'],
                        pointer=f'engineering_evidence.json#/results/{i}/evidence'))
            if invalid:
                row['failed_clamp_bindings']=invalid
                row['facts'].append('Invalid declared clamp contact references prevent credit for a verified installed restraint. Fix the named face bindings; the evaluator does not rewrite the submission. Dependent policy zeros are not measured stress, inertia, or motion failures.')
        if status!='DECIDED' and 'bearing_support' in jobs:
            i,j=jobs['bearing_support'];ev=j.get('evidence',{});suffix=''
            if ev.get('category')=='PIPELINE_GAP':ev=ev.get('evidence',{});suffix='/evidence'
            if ev.get('unresolved_seats') and key in ('RS-01','FR-02','FR-03','FR-04','HC-02','HC-05','SO-INERTIA'):
                row['unresolved_seats']=[dict(connection=v.get('connection'),faces=v.get('faces'),reason=v.get('reason'),
                    granted_constraints=[],pointer=f'engineering_evidence.json#/results/{i}/evidence{suffix}/unresolved_seats/{n}')
                    for n,v in enumerate(ev['unresolved_seats'])]
                row['facts'].append('A curved contact lacks a sufficient whole-seat restraint certificate. No constraints were invented for that connection. Finite sampled free motion alone is not proof of physical escape; independent certified checks retain their own results.')
        if report.get('status')=='REJECTED_INPUT':row['facts'].append('Final submission rejected: benchmark policy zero; physical criterion was not evaluated. See submission_rejection for exact admission reasons.')
        elif unresolved:row['facts'].append('Criterion score is unresolved. Any separate binary failure remains recorded, but missing partial-credit results are not zero.')
        if unresolved:
            row['unresolved_cause']=dict(original_evidence=compact(c.get('evidence')),criterion_status=status,score_status=c.get('score_status'),reason='See original evidence and referenced checking errors; no physical failure is inferred.')
        if key in projected:
            projected_row=projected[key]
            row['points']=projected_row['points']
            row['reported_score_basis']=projected_row['basis']
            if projected_row['basis']=='UNRESOLVED_CRITERION_POLICY_ZERO':
                row['outcome_kind']='UNRESOLVED_CRITERION_POLICY_ZERO'
                row['facts']=[x for x in row['facts'] if x!='Criterion score is unresolved. Any separate binary failure remains recorded, but missing partial-credit results are not zero.']
                row['facts'].append('This unresolved criterion contributes zero to the reported score by the user-selected policy. Raw unresolved status/evidence remains; no measured physical failure or stress is inferred.')
        if not row['facts']:row['facts'].append('Decision follows the linked original criterion and primitive checks. A pass is limited to this criterion; overall feasibility is separate.')
        entries.append(row)
    for key,p in projected.items():
        if key not in {r['criterion'] for r in entries}:
            entries.append(dict(criterion=key,status='NOT_EVALUATED',verdict=None,points=p['points'],
                outcome_kind=p['basis'],facts=[p['reason']],evidence_links=[],
                unresolved_cause=dict(reason='No criterion result was produced',attempt_failure=copy.deepcopy(report.get('attempt_failure')))))
    checking_errors=[]
    def causes(value,pointer):
        found=[]
        if isinstance(value,dict):
            if value.get('category') in ('PIPELINE_GAP','EXECUTION_ERROR','SUBMISSION_ERROR','SUBMISSION_NAMING_ERROR') or value.get('error') or value.get('error_type'):
                found.append(dict(pointer=pointer,category=value.get('category'),error_type=value.get('error_type'),
                    error=value.get('error'),evidence_preview=compact(value)))
            else:
                for k,v in value.items():found.extend(causes(v,pointer+'/'+str(k)))
        elif isinstance(value,list):
            for i,v in enumerate(value):found.extend(causes(v,pointer+'/'+str(i)))
        return found
    for jid,(i,j) in jobs.items():
        found=causes(j,f'engineering_evidence.json#/results/{i}')
        if found or j.get('status') not in ('DECIDED',):
            checking_errors.append(dict(job=jid,method=j.get('method'),status=j.get('status'),
                result_sha256=digest(j),pointer=f'engineering_evidence.json#/results/{i}',
                causes=found or [dict(reason='No complete checking result',evidence_preview=compact(j))]))
    return dict(schema=VERSION,score=report.get('score'),feasible=report.get('feasible'),
        engineering_sha256=digest(raw) if raw else None,criteria=entries,
        score_policy=projection.get('id'),unresolved_criteria=projection.get('unresolved_criteria',[]),checking_errors=checking_errors,
        submission_rejection=copy.deepcopy(report.get('submission_rejection')),
        attempt_failure=copy.deepcopy(report.get('attempt_failure')),
        interpretation='Explanations only. Original scores, statuses, evidence and policies remain authoritative. Previews may be truncated; follow pointers for full evidence.',
        checks_to_revisit='Recheck the listed failed conditions against the published contract. No particular redesign, added restraint or guaranteed fix is prescribed.')

def render(summary):
    lines=['Evaluation feedback — '+VERSION,
           'Score: '+str(summary['score'])+' / 100; feasible: '+str(summary['feasible']),
           'Read feedback.json for structured facts and evidence pointers. Full primitive evidence: engineering_evidence.json when present.',
           summary['interpretation'],'']
    if summary.get('submission_rejection'):lines.append('Submission rejected: '+str(summary['submission_rejection']))
    if summary.get('attempt_failure'):lines.append('Attempt error (reported zero policy may apply): '+str(summary['attempt_failure']))
    for error in summary.get('checking_errors',[]):
        lines.append('Checking error: '+str(error))
    for r in summary['criteria']:
        lines.append(f"{r['criterion']}: {r['outcome_kind']} / {r['verdict']} / points={r['points']}")
        for fact in r['facts']:lines.append('  '+str(fact))
        for key in ('unresolved_cause','reported_score_basis','naming_errors','partial_credit','sourcing_credit','support_failures','clip_restraint','source_failures','inertia_failure','strength','signed_readiness','retainer_installation_rejections','failed_clamp_bindings','unresolved_seats','support_network_gap'):
            if key in r:lines.append('  '+key+': '+str(r[key]))
        for u in r.get('failed_occurrences',[]):lines.append('  Occurrence '+u['instance']+': '+str(u['facts']))
        lines.append('')
    if summary.get('revision_guidance'):lines.append('Next revision: '+summary['revision_guidance'])
    return '\n'.join(lines)+'\n'
