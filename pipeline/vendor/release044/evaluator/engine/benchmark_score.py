"""Internal criterion producers for the complete non-FEM profile.

Missing/failed execution yields no score. A witnessed engineering NO contributes
zero only to its published criterion; feasibility is reported separately.
"""
from execution import criterion_report

def criterion_rows(raw,ctx,criterion_ids=None):
    """Produce only explicitly requested criterion rows; no CAD job dispatch.

    Full evaluation uses the identical all-criterion path via assemble().
    Selected rows are later combined with immutable prior resolved rows by the
    separately bound selective-repair protocol, not scored as a smaller rubric.
    """
    from registry import criteria_for_scope
    allowed=set(criteria_for_scope(raw.get('scope','benchmark_no_torque')))
    selected=allowed if criterion_ids is None else set(criterion_ids)
    if not selected or not selected <= allowed:
        raise ValueError('Unknown or empty criterion selection')
    scope=raw.get('scope','benchmark_no_torque')
    known={'operating_kinematics','joint_realization','all_component_static_strength','inventory','bearing_support','transmission','external_mounting','catalog','manufacturing','metrics','envelope','output_inserts','assembly_state','assembly_translation','assembly_tools','driver','nominal_receiver','installed_thread','screw_head','interference_compatibility','local_clamp'}
    if any(r['method'] not in known for r in raw['results']):raise ValueError('Unmapped evaluation obligation cannot be omitted from full scoring')
    jobs={r['id']:r for r in raw['results']};rows=[]
    def combine(key,items,extra=None):
        from dependency_rules import conjunction
        return conjunction(key,items,jobs,extra)
    def methods(names):return [r['id'] for r in raw['results'] if r['method'] in names]
    def mounting_group(kind):
        r=jobs.get('external_mounting',{})
        from naming_policy import evidence_payload
        groups=evidence_payload(r).get('groups',[])
        g=next((g for g in groups if g['kind']==kind),None)
        if g and all(c.get('category')=='ENGINEERING' and c.get('verdict') in ('YES','NO') for c in g['checks']):
            return dict(status='DECIDED',verdict='NO' if any(c['verdict']=='NO' for c in g['checks']) else 'YES',evidence=g)
        return dict(status='EVALUATOR_ERROR',verdict=None,evidence={'reason':'External mount group incomplete'})
    jobs['mount:base']=mounting_group('base');jobs['mount:output']=mounting_group('output')
    transmission=jobs.get('transmission',{});motion=transmission.get('evidence',{}).get('motion',{})
    if transmission.get('status')=='DECIDED' and motion.get('status') in ('COMPLETE','PHYSICAL_NO'):
        rate=motion.get('input_output_ratio_interval',[None,None])
        driven=motion.get('status')=='COMPLETE' and motion.get('unique_input_ratio',motion.get('unique')) and all(v is not None and abs(v)>1e-7 for v in rate)
        jobs['output_motion']=dict(status='DECIDED',verdict='YES' if driven else 'NO',evidence=motion)
        jobs['functional_stages']=dict(status='DECIDED',verdict='YES' if transmission['evidence'].get('functional_two_stages') else 'NO',evidence=transmission['evidence'])
    support=jobs.get('operating_kinematics',{}) if 'operating_kinematics.json' in ctx['documents'] else jobs.get('bearing_support',{})
    stationary=[q for q in support.get('evidence',{}).get('queries',[]) if q['id'].startswith('stationary:')]
    expected=set(ctx['documents'].get('rotational_support.json',{}).get('stationary',[]))
    if {q['a'] for q in stationary}==expected and support.get('status')=='DECIDED':
        jobs['stationary']=dict(status='DECIDED',verdict='NO' if any(q['verdict']=='NO' for q in stationary) else 'YES',evidence=stationary)
    else:
        from stationary_certificate import sufficient
        support_evidence=support.get('evidence',{})
        if support_evidence.get('category')=='PIPELINE_GAP':support_evidence=support_evidence.get('evidence',{})
        proof=support_evidence.get('stationary_certificate',{})
        ground=ctx['documents'].get('rotational_support.json',{}).get('grounded',[])
        if support.get('status') in ('DECIDED','EVALUATOR_ERROR') and ground and sufficient(proof,expected,ground[0]):
            jobs['stationary']=dict(status='DECIDED',verdict='YES',evidence=proof)
        else:jobs['stationary']=dict(status='EVALUATOR_ERROR',verdict=None)
    definitions={
      'HC-02':['transmission'],'HC-03':['envelope'],'HC-04':['output_inserts','mount:output'],
      'HC-06':methods(['nominal_receiver','installed_thread','screw_head']),
      'AS-01':methods(['assembly_state','assembly_translation','assembly_tools','driver'])+['external_mounting'],
      'RS-01':['bearing_support'],'SRC-01':['catalog'],'MF-01':['manufacturing'],
      'FIT-01':methods(['interference_compatibility'])+['assembly_translation'],
      'FR-04':['stationary','mount:base'],
      'FR-03':['output_motion','output_inserts','mount:output'],
      'FR-02':['functional_stages','bearing_support','stationary','mount:base']}
    if 'operating_kinematics.json' in ctx['documents']:
        for key in ('HC-02','FR-02','FR-03','FR-04','RS-01'):
            definitions[key].append('joint_realization')
    if scope=='benchmark':definitions['HC-05']=['all_component_static_strength']
    for key,items in definitions.items():
        if key not in selected:continue
        row=combine(key,items)
        if key=='FR-04' and isinstance(jobs['stationary'].get('evidence'),dict):
            row['evidence']['details']['stationary_certificate']=jobs['stationary']['evidence']
        if key=='SRC-01' and 'sourcing_credit' in jobs.get('catalog',{}).get('evidence',{}):
            row['sourcing_credit']=jobs['catalog']['evidence']['sourcing_credit']
            row['evidence']['details']=jobs['catalog']['evidence']
            row['points']=row['sourcing_credit']['points']
            if jobs['catalog']['evidence'].get('source_policy_zeros'):
                row.update(policy_id='bounded-unverified-sourcing-zero-v1',decision_basis='VERIFIED_FACTS_AND_EXPLICIT_SOURCE_POLICY')
        if key=='AS-01' and row['status']=='DECIDED' and row['verdict']=='NO':row['points']=0.
        if key in ('AS-01','FIT-01') and row['status']=='DECIDED':
            from retainer_installation_policy import decisions,POLICY_ID as RETAINER_POLICY
            rejected=decisions(jobs.get('assembly_translation',{}))
            if rejected:
                row.update(points=0.,verdict='NO',decision_basis='BENCHMARK_POLICY',policy_id=RETAINER_POLICY,physical_installability_verdict=None)
                row['evidence']['details']['retainer_installation_rejections']=rejected
        strength=jobs.get('all_component_static_strength',{})
        if key=='HC-05' and strength.get('decision_basis')=='BENCHMARK_POLICY':
            from fem_outcome_policy import POLICY_ID,valid_result
            proof=strength.get('evidence',{})
            if proof.get('policy_id')==POLICY_ID:
                proposed=dict(category='BENCHMARK_POLICY',verdict='NO',predicate='all_component_static_strength',evidence=proof)
                if not valid_result(ctx,{'method':'all_component_static_strength'},proposed):raise ValueError('Unevaluable FEM zero lacks current-worker evidence')
                row.update(policy_id=POLICY_ID)
            else:
                from assembly_failure_policy import certificate
                proof=certificate(ctx)
                assembly=next((r for r in rows if r['id']=='AS-01'),None)
                if assembly is None:
                    # Certificate check only; no new assembly job or criterion result.
                    assembly=combine('AS-01',definitions['AS-01'])
                if not proof or strength.get('evidence')!=proof or assembly['status']!='DECIDED' or assembly['verdict']!='NO':raise ValueError('Assembly policy zero lacks matching current-worker AS-01 failure')
            row.update(points=0.,decision_basis='BENCHMARK_POLICY',physical_strength_verdict=None,fem_execution=proof['fem_execution'])
            row['evidence']['details']=proof
        if key=='HC-05' and strength.get('status')=='DECIDED':
            from fem_outcome_policy import report,POLICY_ID
            if strength.get('decision_basis')!='BENCHMARK_POLICY' or strength.get('evidence',{}).get('policy_id')==POLICY_ID:
                row['strength_report']=report(strength)
                row['zero_reason']=row['strength_report']['reason'] if row['verdict']=='NO' else None
                row['evidence']['details']=strength['evidence']
                row['fem_execution']=row['strength_report']['fem_execution']
        if key in ('FR-02','MF-01'):
            from partial_credit import attach
            row=attach(row,ctx,jobs)
        rows.append(row)
    metric=jobs.get('metrics',{});inventory=jobs.get('inventory',{})
    from benchmark_inventory import dimensional_objectives
    dimensions=dimensional_objectives(inventory['evidence']) if inventory.get('status')=='DECIDED' else None
    dimensional_job=inventory
    if dimensions is None:
        from product_dimensions import verified
        proof=jobs.get('envelope',{}).get('evidence',{}).get('product_dimensions')
        if verified(proof,ctx):
            dimensions=dimensional_objectives(dict(parts=proof['parts']))
            dimensional_job=dict(status='DECIDED',verdict='YES')
            dimensions['source_certificate']=proof
    for key,job,points,evidence in [
      ('SO-MASS',metric,metric.get('evidence',{}).get('mass_points'),metric.get('evidence')),
      ('SO-INERTIA',metric,metric.get('evidence',{}).get('inertia_points'),metric.get('evidence')),
      ('SO-DIAMETER',dimensional_job,dimensions['diameter_points_interval'][0] if dimensions else None,dimensions),
      ('SO-HEIGHT',dimensional_job,dimensions['height_points'] if dimensions else None,dimensions)]:
        if key not in selected:continue
        if key in ('SO-MASS','SO-INERTIA'):
            details=metric.get('evidence',{})
            if details.get('category')=='PIPELINE_GAP':details=details.get('evidence',{})
            independent=details.get('mass_result' if key=='SO-MASS' else 'inertia_result')
            if independent is not None:
                job=dict(status=independent['status'],verdict=independent.get('verdict','YES'));points=independent.get('points');evidence=independent
        from registry import CRITERIA,BASE_WEIGHTS
        if points is not None:points=points*CRITERIA[key]['weight']/BASE_WEIGHTS[key]
        rows.append(dict(id=key,status='DECIDED' if job.get('status')=='DECIDED' and points is not None else 'EVALUATOR_ERROR',
                         verdict=job.get('verdict','YES') if key=='SO-INERTIA' and job.get('status')=='DECIDED' and points is not None else 'YES' if job.get('status')=='DECIDED' and points is not None else None,points=points,evidence=evidence or {'reason':'Metric unavailable'}))
    from dependency_rules import resolve
    from naming_policy import resolve as resolve_naming
    return resolve_naming(resolve(rows,jobs),ctx,jobs)


def assemble(raw,ctx):
    return criterion_report(criterion_rows(raw,ctx),raw.get('scope','benchmark_no_torque'))
