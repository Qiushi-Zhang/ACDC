"""Pure, fail-closed selective reevaluation protocol for decisions 171/172.

No CAD, provider, filesystem, subprocess, or scoring implementation lives here.
The caller verifies the on-disk bindings and supplies the unchanged RSS project
callback. A plan authorizes no launch and establishes no engineering fact.
"""
import copy
import hashlib
import json
import math
import re
from protocol import ProtocolError as PreviousProtocolError

SCHEMA = 'selective-unresolved-repair172-v2'
PROJECTION = 'rss-pre-exp-verified-credit-v1'
WEIGHTS = {'FR-02':8.6,'FR-03':7.65,'FR-04':3,'HC-02':5.27,'HC-03':5.27,
           'HC-04':5.27,'HC-05':8.77,'HC-06':5.27,'AS-01':5,'MF-01':9.45,
           'RS-01':5,'FIT-01':3,'SRC-01':5.95,'SO-MASS':4.35,
           'SO-DIAMETER':4.35,'SO-HEIGHT':4.35,'SO-INERTIA':9.45}
PROTECTED = {'AccountingFault', 'SpendLimit', 'IntegrityFailure', 'Cancelled',
             'KeyboardInterrupt', 'SystemExit'}
# Full producer possibilities, not a dependency rerun closure. The diagnosed
# bug must identify a nonempty subset of these methods for each target.
PRODUCERS = {
    'HC-02': ('transmission', 'joint_realization'),
    'HC-03': ('envelope',),
    'HC-04': ('output_inserts', 'external_mounting'),
    'HC-05': ('all_component_static_strength',),
    'HC-06': ('nominal_receiver', 'installed_thread', 'screw_head'),
    'AS-01': ('assembly_state', 'assembly_translation', 'assembly_tools', 'driver', 'external_mounting'),
    'RS-01': ('bearing_support', 'joint_realization'),
    'SRC-01': ('catalog',),
    'MF-01': ('manufacturing',),
    'FIT-01': ('interference_compatibility', 'assembly_translation'),
    'FR-04': ('operating_kinematics', 'bearing_support', 'external_mounting', 'joint_realization'),
    'FR-03': ('transmission', 'output_inserts', 'external_mounting', 'joint_realization'),
    'FR-02': ('transmission', 'bearing_support', 'operating_kinematics', 'external_mounting', 'joint_realization'),
    'SO-MASS': ('metrics',),
    'SO-INERTIA': ('metrics',),
    'SO-DIAMETER': ('inventory', 'envelope'),
    'SO-HEIGHT': ('inventory', 'envelope'),
}


class ProtocolError(PreviousProtocolError):
    """Input cannot establish a permitted selective merge; do not launch."""


def _require(condition, message):
    if not condition:
        raise ProtocolError(message)


def _clean(value, pointer='$'):
    """Reject, rather than sanitize, malformed JSON and protected outcomes."""
    if isinstance(value, dict):
        _require(all(isinstance(k, str) for k in value), 'Non-string key at '+pointer)
        _require(value.get('status') != 'CANCELLED' and
                 not any(isinstance(value.get(k),str) and value[k] in PROTECTED for k in ('error_type','type','error')) and
                 not str(value.get('reason', '')).startswith('INTEGRITY_HALT'),
                 'Protected outcome at '+pointer)
        for key, child in value.items():
            _clean(child, pointer+'/'+key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _clean(child, pointer+'/'+str(index))
    else:
        _require(value is None or type(value) in (str, bool, int, float), 'Not JSON at '+pointer)
        _require(type(value) is not float or math.isfinite(value), 'Nonfinite value at '+pointer)


def digest(value):
    _clean(value)
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _sha(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _same(a, b):
    return digest(a) == digest(b)


def _rows(rows, allowed, exact=True):
    _require(isinstance(rows, list), 'Rows are not a list')
    result = {}
    for row in rows:
        _require(isinstance(row, dict) and isinstance(row.get('id'),str) and row['id'] in allowed, 'Malformed or unexpected row')
        _require(row['id'] not in result, 'Duplicate row '+row['id'])
        result[row['id']] = row
    _require(not exact or set(result) == set(allowed), 'Criterion population changed')
    return result


def _profile(profile):
    _clean(profile)
    rules = profile.get('criteria')
    _require(isinstance(rules, dict) and set(rules) == set(PRODUCERS), 'Expected all 17 criteria')
    _require(profile.get('maximum_points') == 100 and profile.get('normalization', 'none') == 'none', 'Changed score policy')
    _require(all(isinstance(r, dict) and _finite(r.get('weight')) and r['weight'] > 0 for r in rules.values()), 'Invalid weights')
    _require({key:rule['weight'] for key,rule in rules.items()} == WEIGHTS, 'Authoritative weights changed')
    _require(math.isclose(math.fsum(r['weight'] for r in rules.values()), 100, abs_tol=1e-12), 'Weights do not sum to 100')
    return rules


def _binding(binding):
    _clean(binding)
    _require(isinstance(binding, dict) and _sha(binding.get('package_sha256')) and
             isinstance(binding.get('release'), dict) and binding['release'], 'Missing package/release binding')
    inputs = binding.get('input_hashes')
    _require(isinstance(inputs, dict) and inputs and all(isinstance(k, str) and k and _sha(v) for k, v in inputs.items()), 'Missing exact input hashes')


def _projected(report, profile):
    _clean(report)
    rules = _profile(profile)
    rows = _rows(report.get('criteria'), rules)
    p = report.get('score_projection', {})
    _require(p.get('id') == PROJECTION and p.get('normalization') == 'none' and p.get('maximum_points') == 100, 'Missing original RSS projection')
    projected = _rows(p.get('criteria'), rules)
    for key, row in projected.items():
        _require(row.get('weight') == rules[key]['weight'] and _finite(row.get('points')) and
                 0 <= row['points'] <= row['weight'] and type(row.get('fully_resolved')) is bool,
                 'Invalid projected contribution '+key)
        _require(row.get('original_criterion_sha256') == digest(rows[key]), 'Criterion/projection binding differs '+key)
        criterion=rows[key];rule=rules[key]
        if criterion.get('partial_credit') is not None:
            certificate=_occurrence(criterion,rule['weight'])
            expected_points=certificate['points_bounds'][0]
            expected_resolved=certificate['unresolved']==0
        else:
            if key=='SRC-01' and criterion.get('sourcing_credit') is not None:
                _sourcing_validate(criterion,rule['weight'],report.get('input_hashes'))
            expected_resolved=(criterion.get('status')=='DECIDED' and criterion.get('verdict') in ('YES','NO') and criterion.get('score_status')!='UNRESOLVED')
            expected_points=criterion.get('points')
            if expected_resolved and not rule.get('score_rule') and not key.startswith('SO-'):
                binary=rule['weight'] if criterion['verdict']=='YES' else 0.
                _require(expected_points is None or _finite(expected_points) and math.isclose(expected_points,binary,rel_tol=1e-12,abs_tol=1e-12), 'Contradictory binary criterion '+key)
                expected_points=binary
            if not expected_resolved:
                expected_points=0.
            _require(_finite(expected_points) and 0<=expected_points<=rule['weight'], 'Invalid criterion contribution '+key)
        _require(row['fully_resolved']==expected_resolved and math.isclose(row['points'],expected_points,rel_tol=1e-12,abs_tol=1e-12), 'Criterion contribution/projection differs '+key)
    total = math.fsum(row['points'] for row in projected.values())
    _require(report.get('score') == p.get('score') and _finite(report.get('score')) and
             math.isclose(total, report['score'], rel_tol=1e-12, abs_tol=1e-12), 'Projection sum differs')
    _require(p.get('unresolved_criteria') == [r['id'] for r in p['criteria'] if not r['fully_resolved']], 'Unresolved population differs')
    _require(not p.get('scoring_errors'), 'Malformed prior scoring rows cannot be selectively repaired')
    raw = report.get('raw_evaluation')
    _require(isinstance(raw, dict) and digest(raw) == p.get('raw_report_sha256') and
             _same(raw.get('criteria'), report['criteria']), 'Original projection input binding differs')
    return rows, projected


def select_plan(prior_report, profile, attribution, old_binding, new_binding, selected=None):
    """Build an object-bound plan, without authorizing execution.

    Bindings: {package_sha256, release: {...}, input_hashes: {path: sha}}.
    Attribution: {decisions:[171,172], criteria:[{id,
    classification:'CONFIRMED_EVALUATOR_BUG', reason, evidence_hashes:{path:sha},
    producer_methods:[...]}]}. All selected criteria must have such a diagnosis.
    Explicit selected is an exact nonempty subset; None selects diagnosed rows.
    """
    rows, projected = _projected(prior_report, profile)
    _binding(old_binding)
    _binding(new_binding)
    _clean(attribution)
    _require(_same(old_binding['input_hashes'], new_binding['input_hashes']), 'Submission/input hashes changed')
    _require(_same(prior_report.get('release'), old_binding['release']), 'Prior release differs')
    _require(prior_report.get('input_hashes') == old_binding['input_hashes'], 'Prior input hashes differ')
    _require(old_binding['package_sha256'] != new_binding['package_sha256'], 'Repair needs a separate immutable package')
    _require(isinstance(attribution, dict) and set(attribution.get('decisions', [])) == {171, 172}, 'Missing decisions 171/172')
    diagnoses = _rows(attribution.get('criteria'), rows, exact=False)
    wanted = list(diagnoses) if selected is None else selected
    _require(isinstance(wanted, list) and wanted and all(isinstance(k,str) for k in wanted) and len(set(wanted)) == len(wanted) and set(wanted) <= set(diagnoses), 'Invalid target population')
    wanted = [key for key in profile['criteria'] if key in wanted]
    methods = set()
    for key in wanted:
        d = diagnoses[key]
        _require(projected[key]['fully_resolved'] is False, 'Cannot rerun a resolved criterion '+key)
        _require(d.get('classification') == 'CONFIRMED_EVALUATOR_BUG' and isinstance(d.get('reason'), str) and d['reason'].strip(), 'Unconfirmed evaluator cause '+key)
        evidence = d.get('evidence_hashes')
        _require(isinstance(evidence, dict) and evidence and all(isinstance(k, str) and k and _sha(v) for k, v in evidence.items()), 'Unbound attribution evidence '+key)
        producers = d.get('producer_methods')
        _require(isinstance(producers, list) and producers and all(isinstance(k,str) for k in producers) and len(set(producers)) == len(producers) and
                 set(producers) <= set(PRODUCERS[key]), 'Unmapped bug producer '+key)
        methods.update(producers)
    core = dict(schema=SCHEMA, selected_criteria=wanted, producer_methods=sorted(methods),
                retained_criteria=[key for key in profile['criteria'] if key not in wanted],
                prior_report_sha256=digest(prior_report), profile_sha256=digest(profile),
                attribution=copy.deepcopy(attribution), attribution_sha256=digest(attribution),
                old_binding=copy.deepcopy(old_binding), new_binding=copy.deepcopy(new_binding),
                prior_criterion_sha256={key:digest(row) for key,row in rows.items()},
                prior_projection_sha256={key:digest(row) for key,row in projected.items()},
                policy='Only diagnosed unresolved criteria; all other rows remain exact; no normalization')
    return dict(core, plan_sha256=digest(core))


def _plan(plan):
    _clean(plan)
    _require(isinstance(plan, dict) and plan.get('schema') == SCHEMA, 'Unknown selective plan')
    core = {k:v for k,v in plan.items() if k != 'plan_sha256'}
    _require(plan.get('plan_sha256') == digest(core), 'Selective plan changed')


def select_jobs(plan, compiled_jobs, prior_jobs):
    """Choose jobs once in canonical compiled order; preserve every other row.

    compiled_jobs is a list, prior_jobs an engineering report with results and
    expected_obligations. Caller must independently validate dependency closure,
    input/code/artifact bindings, and original compiled argument hashes. This
    function binds the supplied compiled arguments in its returned job manifest.
    """
    _plan(plan)
    _clean(compiled_jobs)
    _clean(prior_jobs)
    _require(isinstance(compiled_jobs, list) and compiled_jobs, 'Missing compiled jobs')
    ids = [j.get('id') for j in compiled_jobs if isinstance(j, dict)]
    _require(len(ids) == len(compiled_jobs) and all(isinstance(x,str) and x for x in ids) and len(set(ids)) == len(ids), 'Invalid compiled IDs')
    rows = prior_jobs.get('results', [])
    _require(prior_jobs.get('expected_obligations') == ids and isinstance(rows, list) and [r.get('id') for r in rows if isinstance(r,dict)] == ids, 'Prior job population/order differs')
    chosen, reused, bindings = [], [], {}
    for job, row in zip(compiled_jobs, rows):
        _require(isinstance(job.get('method'), str) and job.get('method') == row.get('method') and
                 isinstance(job.get('source_path'), str) and job.get('source_path') == row.get('source_path') and
                 isinstance(job.get('arguments'), dict), 'Prior compiled job identity differs')
        bindings[job['id']] = digest(job)
        (chosen if job['method'] in plan['producer_methods'] else reused).append(job['id'])
    _require(chosen and set(plan['producer_methods']) <= {j['method'] for j in compiled_jobs if j['id'] in chosen}, 'Bug producer missing from admitted jobs')
    return dict(schema=SCHEMA+'-jobs', plan_sha256=plan['plan_sha256'], selected_jobs=chosen,
                reused_jobs=reused, compiled_sha256=digest(compiled_jobs),
                compiled_job_sha256=bindings, prior_engineering_sha256=digest(prior_jobs),
                prior_result_sha256={r['id']:digest(r) for r in rows},
                dependency_validation='CALLER_REQUIRED_BEFORE_EXECUTION')


def _occurrence(row, weight):
    """Validate the same fixed-population arithmetic consumed by RSS project."""
    p = row.get('partial_credit')
    key = row['id']
    _require(key in ('FR-02','MF-01') and isinstance(p, dict), 'Unsupported partial-credit schema')
    _require(p.get('rule') == 'occurrence-functional-credit-v1' and p.get('population') ==
             {'FR-02':'rotating_components','MF-01':'custom_printed_occurrences'}[key] and _sha(p.get('source_sha256')), 'Occurrence rule/binding differs')
    units, expected = p.get('units'), p.get('expected_instances')
    _require(isinstance(units,list) and isinstance(expected,list), 'Missing occurrence population')
    names=[]
    for u in units:
        _require(isinstance(u,dict) and isinstance(u.get('instance'),str) and u['instance'] and
                 u.get('verdict') in ('YES','NO',None) and isinstance(u.get('evidence'),dict) and u['evidence'], 'Invalid occurrence unit')
        names.append(u['instance'])
    _require(names == expected and len(set(names)) == len(names) and (names or key == 'MF-01'), 'Occurrence denominator changed')
    n=len(units); yes=sum(u['verdict']=='YES' for u in units); no=sum(u['verdict']=='NO' for u in units); unknown=n-yes-no
    _require(all(type(p.get(k)) is int and p[k] == v for k,v in dict(total=n,passed=yes,failed=no,unresolved=unknown).items()), 'Occurrence counts differ')
    bounds=[weight*yes/n,weight*(yes+unknown)/n] if n else [weight,weight]
    for value in (p.get('points_bounds'),row.get('points_bounds')):
        _require(isinstance(value,list) and len(value)==2 and all(_finite(a) and math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12) for a,b in zip(value,bounds)), 'Occurrence bounds differ')
    points=None if unknown else bounds[0]
    _require(p.get('points') == points and row.get('points') == points and
             row.get('score_status') == ('UNRESOLVED' if unknown else 'DECIDED'), 'Occurrence point/status mismatch')
    return p


def _merge_units(old, new, weight):
    if old.get('partial_credit') is None:
        _require(new.get('partial_credit') is None, 'Candidate changes criterion credit schema')
        return copy.deepcopy(new), []
    a,b = _occurrence(old,weight),_occurrence(new,weight)
    _require(a['expected_instances'] == b['expected_instances'] and a['population'] == b['population'] and
             a['source_sha256'] == b['source_sha256'], 'Occurrence input/population binding changed')
    merged=copy.deepcopy(new); units=[]; retained=[]
    for left,right in zip(a['units'],b['units']):
        if left['verdict'] in ('YES','NO'):
            _require(right['verdict'] == left['verdict'], 'Candidate contradicts a decided occurrence')
            units.append(copy.deepcopy(left)); retained.append(left['instance'])
        else:
            units.append(copy.deepcopy(right))
    p=merged['partial_credit'];p['units']=units
    n=len(units);yes=sum(u['verdict']=='YES' for u in units);no=sum(u['verdict']=='NO' for u in units);unknown=n-yes-no
    bounds=[weight*yes/n,weight*(yes+unknown)/n] if n else [weight,weight]
    p.update(total=n,passed=yes,failed=no,unresolved=unknown,points=None if unknown else bounds[0],points_bounds=bounds)
    merged.update(points=p['points'],points_bounds=copy.deepcopy(bounds),score_status='UNRESOLVED' if unknown else 'DECIDED')
    _occurrence(merged,weight)
    _require(not any(u['verdict']=='NO' for u in units) or merged.get('verdict')!='YES', 'Full pass contradicts a failed occurrence')
    return merged,retained


def _legacy_sourcing_validate(row, weight):
    """Reconstruct the existing purchased-unit certificate from bound facts.

    This is data/arithmetic validation only, mirroring sourcing_credit.py's
    published certificate rule. It never fetches or certifies supplier facts.
    """
    details=row.get('evidence',{}).get('details')
    _require(isinstance(details,dict), 'Missing sourcing evidence details')
    evidence=copy.deepcopy(details);supplied=evidence.pop('sourcing_credit',None)
    population=evidence.get('sourcing_population');facts=evidence.get('units',{})
    _require(isinstance(population,list) and population and isinstance(facts,dict), 'Missing sourced population/facts')
    names=[];members=[]
    for unit in population:
        _require(isinstance(unit,dict) and isinstance(unit.get('id'),str) and unit['id'] and
                 isinstance(unit.get('item_id'),str) and isinstance(unit.get('members'),list) and
                 all(isinstance(x,str) and x for x in unit['members']), 'Malformed sourcing population unit')
        names.append(unit['id']);members.extend(unit['members'])
    _require(len(set(names))==len(names) and len(set(members))==len(members) and set(facts)<=set(names), 'Duplicate/unexpected sourcing population')
    checks={k:evidence.get(k,[]) for k in ('failures','gaps','input_errors','source_policy_zeros')}
    for values in checks.values():
        _require(isinstance(values,list) and all(isinstance(r,dict) and (r.get('unit') is None or r['unit'] in names) for r in values), 'Malformed sourcing receipt')
    def relevant(receipt,unit):
        return (receipt['unit']==unit['id'] if receipt.get('unit') is not None else
                receipt['item_id']==unit['item_id'] if receipt.get('item_id') is not None else True)
    units=[]
    for unit in population:
        local={k:[r for r in values if relevant(r,unit)] for k,values in checks.items()}
        fact=facts.get(unit['id'])
        _require(fact is None or isinstance(fact,dict) and fact.get('unit')==unit, 'Sourcing fact/unit binding differs')
        complete=bool(fact and fact.get('binding') and fact.get('cad_dimensions') and
                      isinstance(fact.get('dimensions'),dict) and all(k in fact['dimensions'] for k in fact['cad_dimensions']))
        if local['input_errors']:state,credit='INVALID_INPUT',None
        elif local['failures']:state,credit='VERIFIED_MISMATCH',0
        elif local['source_policy_zeros']:
            _require(all(r.get('policy_id')=='bounded-unverified-sourcing-zero-v1' for r in local['source_policy_zeros']), 'Unknown sourcing zero policy')
            state,credit='UNVERIFIED_POLICY_ZERO',0
        elif local['gaps'] or not complete:state,credit='UNRESOLVED',None
        else:state,credit='VERIFIED_MATCH',1
        units.append(dict(unit=unit['id'],item_id=unit['item_id'],members=unit['members'],outcome=state,credit=credit,
                          maximum_credit=1,evidence=local,verified_facts_sha256=digest(fact) if fact else None))
    def summary(values):
        n=len(values);yes=sum(x['credit']==1 for x in values);no=sum(x['credit']==0 for x in values);unknown=n-yes-no
        return dict(total_units=n,credited_units=yes,zero_credit_units=no,unresolved_units=unknown,
                    percentage=100*yes/n if n and not unknown else None,
                    percentage_bounds=[100*yes/n,100*(yes+unknown)/n] if n else [None,None])
    totals=summary(units)
    expected=dict(rule='purchased-unit-sourcing-percentage-v1',population='purchased_units_excluding_supplied_items',
                  source_sha256=digest(dict(population=population,evidence=evidence)),**totals,
                  items=[dict(item_id=item,**summary([u for u in units if u['item_id']==item])) for item in sorted({u['item_id'] for u in population})],
                  units=units,maximum_points=weight,
                  points=weight*totals['percentage']/100 if totals['percentage'] is not None else None,
                  points_bounds=[weight*x/100 if x is not None else None for x in totals['percentage_bounds']],
                  full_sourcing_pass=bool(units) and all(u['credit']==1 for u in units))
    _require(_same(supplied,expected) and _same(row.get('sourcing_credit'),expected) and row.get('points')==expected['points'], 'Sourcing evidence/arithmetic differs')
    _require(row.get('verdict')!='YES' or expected['full_sourcing_pass'], 'Sourcing pass contradicts unit evidence')
    return expected


def _agent_sourcing_validate(row,weight,input_hashes):
    """Faithful decision() bookkeeping; never reconsider source semantics.

    The saved credit includes hashes, not source payloads/native API receipts.
    This validates their shapes and exact input/model binding; the caller still
    verifies the cited source objects and actual native request/response files.
    """
    details=row.get('evidence',{}).get('details')
    credit=row.get('sourcing_credit')
    _require(isinstance(details,dict) and isinstance(credit,dict) and
             details.get('policy_id')=='agent-authoritative-sourcing-v1' and
             _same(details.get('sourcing_credit'),credit), 'Agent sourcing envelope differs')
    population=details.get('sourcing_population');units=credit.get('units')
    _require(isinstance(population,list) and isinstance(units,list), 'Agent sourcing population missing')
    names=[];members=[]
    for unit in population:
        _require(isinstance(unit,dict) and isinstance(unit.get('id'),str) and unit['id'] and
                 isinstance(unit.get('item_id'),str) and unit['item_id'] and
                 isinstance(unit.get('members'),list) and unit['members'] and
                 all(isinstance(x,str) and x for x in unit['members']), 'Malformed purchased unit identity')
        names.append(unit['id']);members.extend(unit['members'])
    _require(len(set(names))==len(names) and len(set(members))==len(members) and len(units)==len(population), 'Agent sourcing full population differs')
    outcomes={'VERIFIED_MATCH':1,'VERIFIED_MISMATCH':0,'UNVERIFIED_POLICY_ZERO':0}
    for identity,unit in zip(population,units):
        _require(isinstance(unit,dict) and unit.get('unit')==identity['id'] and
                 unit.get('item_id')==identity['item_id'] and unit.get('members')==identity['members'], 'Agent purchased unit binding differs')
        _require(unit.get('outcome') in outcomes and type(unit.get('credit')) is int and
                 unit['credit']==outcomes[unit['outcome']] and type(unit.get('maximum_credit')) is int and unit['maximum_credit']==1 and
                 unit.get('decision_basis')=='EVALUATOR_AGENT' and isinstance(unit.get('reason'),str) and unit['reason'].strip(), 'Agent sourcing decision malformed')
        citations=unit.get('evidence_ids');hashes=unit.get('source_evidence_sha256')
        _require(isinstance(citations,list) and all(isinstance(x,str) and x for x in citations) and len(set(citations))==len(citations) and
                 isinstance(hashes,dict) and set(hashes)==set(citations) and all(_sha(v) for v in hashes.values()), 'Agent source citation/hash binding malformed')
        _require(unit['outcome']=='UNVERIFIED_POLICY_ZERO' or bool(citations), 'Verified sourcing decision has no citation')
        _require(set(unit)=={'unit','item_id','members','outcome','credit','maximum_credit','reason','evidence_ids','decision_basis','source_evidence_sha256'}, 'Agent sourcing unit schema changed')
    evaluator=credit.get('evaluator');bound=credit.get('input_hashes')
    _require(isinstance(evaluator,dict) and evaluator.get('provider')=='openai' and evaluator.get('model')=='gpt-6-astra' and evaluator.get('reasoning')=='high', 'Unexpected sourcing evaluator binding')
    _require(isinstance(bound,dict) and bound and all(isinstance(k,str) and k and _sha(v) for k,v in bound.items()) and
             isinstance(input_hashes,dict) and bound==input_hashes, 'Agent sourcing original input binding differs')
    def subtotal(values):
        n=len(values);yes=sum(u['credit'] for u in values);percentage=100*yes/n if n else 100.
        return dict(total_units=n,credited_units=yes,zero_credit_units=n-yes,unresolved_units=0,
                    percentage=percentage,percentage_bounds=[percentage,percentage])
    totals=subtotal(units);points=weight*totals['credited_units']/totals['total_units'] if units else weight
    expected=dict(rule='agent-authoritative-sourcing-v1',population='purchased_units_excluding_supplied_items',**totals,
                  items=[dict(item_id=k,**subtotal([u for u in units if u['item_id']==k])) for k in sorted({u['item_id'] for u in population})],
                  units=copy.deepcopy(units),maximum_points=weight,points=points,points_bounds=[points,points],
                  full_sourcing_pass=all(u['credit']==1 for u in units),evaluator=copy.deepcopy(evaluator),input_hashes=copy.deepcopy(bound),
                  authority='AGENT_JUDGMENT_NOT_PROGRAMMATIC_PRODUCT_VERIFICATION')
    expected_details=dict(policy_id='agent-authoritative-sourcing-v1',sourcing_population=copy.deepcopy(population),sourcing_credit=expected,
                          failures=[dict(unit=u['unit'],reason=u['reason'],outcome=u['outcome'],evidence_ids=u['evidence_ids']) for u in units if not u['credit']],gaps=[])
    _require(_same(credit,expected) and _same(details,expected_details) and row.get('points')==points and
             row.get('status')=='DECIDED' and row.get('verdict')==('YES' if expected['full_sourcing_pass'] else 'NO') and
             row.get('decision_basis')=='EVALUATOR_AGENT', 'Agent sourcing bookkeeping differs')
    return credit


def _sourcing_validate(row,weight,input_hashes=None):
    rule=row.get('sourcing_credit',{}).get('rule')
    if rule=='agent-authoritative-sourcing-v1':
        return _agent_sourcing_validate(row,weight,input_hashes)
    _require(rule=='purchased-unit-sourcing-percentage-v1', 'Unknown sourcing credit rule')
    return _legacy_sourcing_validate(row,weight)


def _sourcing_units(old, new, weight, input_hashes):
    """SRC certificates also bind full evidence; do not synthesize certificates.

    A fresh sourcing producer may update only previously unknown units. It must
    retain each decided unit exactly, including evidence, and retain population.
    The caller's original sourcing validator remains mandatory; project alone
    does not validate the catalog certificate. Unsupported composite evidence
    is rejected rather than laundering a fresh certificate onto retained facts.
    """
    b=_sourcing_validate(new,weight,input_hashes)
    if old.get('sourcing_credit') is None:
        _require(old.get('status')=='PENDING_AGENT' and old.get('verdict') is None and old.get('points') is None,
                 'Missing prior sourcing certificate is not a pending agent boundary')
        prior_population=old.get('evidence',{}).get('details',{}).get('sourcing_population')
        _require(prior_population is None or _same(prior_population,new.get('evidence',{}).get('details',{}).get('sourcing_population')),
                 'Pending sourcing population differs')
        return []
    a=_sourcing_validate(old,weight,input_hashes)
    _require(isinstance(a,dict) and isinstance(b,dict) and a.get('rule') == b.get('rule'), 'Sourcing credit schema changed')
    ua,ub=a.get('units'),b.get('units')
    _require(isinstance(ua,list) and isinstance(ub,list) and ua and len(ua)==len(ub), 'Sourcing denominator changed')
    names=[u.get('unit') for u in ua if isinstance(u,dict)]
    _require(len(names)==len(ua) and len(set(names))==len(names) and all(isinstance(x,str) and x for x in names), 'Invalid sourcing population')
    _require([u.get('unit') for u in ub if isinstance(u,dict)]==names, 'Sourcing unit order changed')
    retained=[]
    for left,right in zip(ua,ub):
        _require(all(left.get(k)==right.get(k) for k in ('unit','item_id','members','maximum_credit')), 'Sourcing unit identity changed')
        _require(left.get('credit') in (0,1,None) and type(left.get('credit')) is not bool and
                 right.get('credit') in (0,1,None) and type(right.get('credit')) is not bool, 'Invalid sourcing credit')
        if left['credit'] is not None:
            _require(_same(left,right), 'Sourcing producer changed a decided unit; preserve full certificate evidence first')
            retained.append(left['unit'])
    return retained


def _projection_equal(prior, rebuilt):
    """External raw_report_path is an envelope annotation, not score content."""
    a=copy.deepcopy(prior['score_projection']);b=copy.deepcopy(rebuilt['score_projection'])
    a.pop('raw_report_path',None);b.pop('raw_report_path',None)
    _require(_same(a,b) and prior['score']==rebuilt['score'], 'Original projection does not reproduce')


def reproduce_projection(report, profile, project, raw=None):
    """Reproduce an ordinary or selective report without changing project.

    Selective raw envelopes retain the exact old projection rows and their
    hashes. Only cause/provenance fields may differ from a fresh traversal of
    the new engineering object; every arithmetic/status/criterion binding must
    agree with unchanged project before the retained row is restored.
    """
    source=report.get('raw_evaluation',report)
    _clean(source)
    rebuilt=project(copy.deepcopy(source),copy.deepcopy(profile),copy.deepcopy(raw))
    selective=source.get('selective_repair')
    if selective is None:
        return rebuilt
    _require(isinstance(selective,dict) and selective.get('schema')==SCHEMA, 'Malformed selective provenance')
    retained=_rows(selective.get('retained_projection_rows'),profile['criteria'],exact=False)
    hashes=selective.get('retained_projection_sha256')
    expected=set(profile['criteria'])-set(selective.get('selected_criteria',[]))
    _require(set(retained)==expected and isinstance(hashes,dict) and set(hashes)==expected, 'Retained projection population differs')
    numeric=('id','weight','points','basis','fully_resolved','occurrence_credit','raw_status','raw_verdict','raw_points','original_criterion_sha256')
    for row in rebuilt['score_projection']['criteria']:
        key=row['id']
        if key in retained:
            _require(digest(retained[key])==hashes[key] and all(_same(row.get(k),retained[key].get(k)) for k in numeric), 'Retained projection binding differs '+key)
    rebuilt['score_projection']['criteria']=[copy.deepcopy(retained.get(r['id'],r)) for r in rebuilt['score_projection']['criteria']]
    return rebuilt


def merge_reports(plan, prior_report, candidate_report, profile, project, prior_raw=None, candidate_raw=None):
    """Return (accepted_report, audit) using unchanged project(report,profile,raw).

    candidate_report is the unprojected new-version envelope; criteria may be
    selected-only or all17. Nonselected candidate rows are ignored, not credited.
    prior_raw/candidate_raw are separately bound engineering evidence objects.
    The caller must validate actual new producer results, physical guards,
    sourcing certificates and artifact hashes before invoking this pure merge.
    The merged raw envelope conservatively remains EVALUATOR_ERROR with null
    total; its explicit RSS projection supplies the fixed-denominator score.
    No full-engine rerun or whole-engine completeness is implied by the merge.
    """
    _plan(plan)
    _require(digest(prior_report)==plan['prior_report_sha256'] and digest(profile)==plan['profile_sha256'], 'Prior report/profile changed')
    expected_plan=select_plan(prior_report,profile,plan['attribution'],plan['old_binding'],plan['new_binding'],plan['selected_criteria'])
    _require(_same(expected_plan,plan), 'Selective plan semantics changed')
    old,projection=_projected(prior_report,profile)
    _clean(candidate_report)
    _clean(prior_raw)
    _clean(candidate_raw)
    _require(isinstance(candidate_report,dict) and 'score_projection' not in candidate_report, 'Candidate must be raw criterion envelope')
    _require(_same(candidate_report.get('release'),plan['new_binding']['release']) and
             candidate_report.get('input_hashes')==plan['new_binding']['input_hashes'], 'Candidate source/input binding differs')
    candidates=_rows(candidate_report.get('criteria'),profile['criteria'],exact=False)
    _require(set(plan['selected_criteria']) <= set(candidates), 'Selected candidate criterion missing')
    rebuilt=reproduce_projection(prior_report,profile,project,prior_raw)
    _projection_equal(prior_report,rebuilt)
    merged_rows=[]; origins={}; retained_units={}
    for key,rule in profile['criteria'].items():
        if key not in plan['selected_criteria']:
            row=copy.deepcopy(old[key]); origin='RETAINED'
        else:
            row,retained=_merge_units(old[key],candidates[key],rule['weight']);origin='SELECTIVE_REEVALUATION'
            if key=='SRC-01':retained=_sourcing_units(old[key],row,rule['weight'],plan['new_binding']['input_hashes'])
            retained_units[key]=retained
        merged_rows.append(row)
        origins[key]=dict(origin=origin,old_criterion_sha256=digest(old[key]),
                          accepted_criterion_sha256=digest(row),
                          candidate_criterion_sha256=digest(candidates[key]) if key in plan['selected_criteria'] else None,
                          old_package_sha256=plan['old_binding']['package_sha256'],
                          accepted_package_sha256=plan['new_binding']['package_sha256'] if origin!='RETAINED' else plan['old_binding']['package_sha256'])
    raw=dict(status='EVALUATOR_ERROR',score=None,feasible=False if any(r.get('status')=='DECIDED' and r.get('verdict')=='NO' for r in merged_rows) else None,
             criteria=merged_rows,coverage={'selective_criterion_merge':True,'full_engine_rerun':False},
             release=copy.deepcopy(plan['new_binding']['release']),input_hashes=copy.deepcopy(plan['new_binding']['input_hashes']),
             elapsed_seconds=candidate_report.get('elapsed_seconds',0),paid_calls=copy.deepcopy(candidate_report.get('paid_calls')),
             selective_repair=dict(schema=SCHEMA,plan_sha256=plan['plan_sha256'],
                 prior_report_sha256=digest(prior_report),candidate_report_sha256=digest(candidate_report),
                 prior_engineering_sha256=digest(prior_raw),candidate_engineering_sha256=digest(candidate_raw),
                 old_binding=copy.deepcopy(plan['old_binding']),new_binding=copy.deepcopy(plan['new_binding']),
                 selected_criteria=copy.deepcopy(plan['selected_criteria']),criterion_origins=origins,
                 retained_projection_rows=[copy.deepcopy(projection[k]) for k in plan['retained_criteria']],
                 retained_projection_sha256={k:digest(projection[k]) for k in plan['retained_criteria']},
                 retained_decided_units=retained_units,
                 scope='Criterion-level composite. Original resolved evidence is retained under its original version.'))
    result=reproduce_projection(raw,profile,project,candidate_raw)
    accepted,projected=_projected(result,profile)
    for key in plan['retained_criteria']:
        _require(_same(accepted[key],old[key]), 'Retained criterion changed '+key)
        # Fully resolved policy-zero causes may mention old engineering hashes;
        # old evidence is intentionally authoritative. Never overwrite these
        # projection rows with a new worker's cause traversal.
        numeric=('id','weight','points','basis','fully_resolved','occurrence_credit','raw_status','raw_verdict','raw_points','original_criterion_sha256')
        _require(all(_same(projected[key].get(k),projection[key].get(k)) for k in numeric), 'Retained contribution changed '+key)
    result['score_projection']['criteria']=[copy.deepcopy(projection[r['id']]) if r['id'] in plan['retained_criteria'] else r for r in result['score_projection']['criteria']]
    # Partial known-unit merging may change a target projection, but can never
    # silently lose verified prior occurrence credit.
    for key in plan['selected_criteria']:
        if old[key].get('partial_credit') is not None:
            _require(projected[key]['points']+1e-12>=projection[key]['points'], 'Verified occurrence credit lost')
    audit=dict(schema=SCHEMA+'-audit',status='PASS_PROTOCOL_ONLY',plan_sha256=plan['plan_sha256'],
               prior_report_sha256=digest(prior_report),candidate_report_sha256=digest(candidate_report),
               accepted_report_sha256=digest(result),merged_projection_input_sha256=digest(raw),
               selected_criteria=copy.deepcopy(plan['selected_criteria']),retained_criteria=copy.deepcopy(plan['retained_criteria']),
               retained_decided_units=retained_units,criterion_origins=origins,
               score=result['score'],maximum_points=100,normalization='none',
               unresolved_criteria=copy.deepcopy(result['score_projection']['unresolved_criteria']),
               notes=['No CAD or source evidence is validated by this pure protocol.',
                      'Actual producer, artifact, dependency and protected-guard validation is the caller responsibility.',
                      'Personal all17 review remains required; this is not feedback approval.'])
    return result,audit
