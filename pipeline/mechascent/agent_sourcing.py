"""SRC-01 is an evaluator-agent judgment, not a supplier parser verdict.

This boundary checks record identity, exhaustive unit accounting and arithmetic
only. No text regex, extracted supplier field or CAD comparison can veto or
replace the agent's sourcing judgment. Mechanical criteria are immutable here.
"""
import copy
import math
from .files import digest

POLICY = 'agent-authoritative-sourcing-v1'
OUTCOMES = {'MATCH', 'MISMATCH', 'UNVERIFIED'}


def pending(ctx, job):
    """Expose existing measurements and submitted declarations without judging."""
    from purchase_inventory import classify
    docs = ctx['documents']
    external = [s['id'] for g in docs.get('external_mounting.json', {}).get('groups', [])
                for s in g.get('interfaces', {}).get('installed_screws', [])]
    population = classify(docs, external)
    inventory = ctx['job_results'].get('inventory', {})
    members = {m for u in population['units'] for m in u['members']}
    measurements=[]
    for part in inventory.get('evidence', {}).get('parts', []):
        if part['instance_id'] not in members:continue
        row={'instance_id':part['instance_id']}
        for name in ('turned_dimensions','countersunk_dimensions'):
            if name in part:
                row[name]={k:v for k,v in part[name].items() if k in ('status','dimensions_mm','reason')}
        measurements.append(row)
    evidence = dict(policy_id=POLICY, authority='EVALUATOR_AGENT',
        sourcing_population=population['units'], population_notes={k:v for k,v in population.items() if k!='units'},
        purchase_bom=docs['purchase_bom.csv'], measured_parts=measurements,
        inventory_status=inventory.get('status'),
        instruction='Agent must judge SRC-01 for every purchased unit using the submission, original measurements and public supplier evidence. No source judgment has been made by code.')
    return dict(id=job['id'], method=job['method'], source_path=job['source_path'],
                status='PENDING_AGENT', verdict=None, evidence=evidence, elapsed_seconds=0.)


def context(raw):
    rows = [r for r in raw.get('results', []) if r.get('id') == 'catalog']
    if len(rows) != 1 or rows[0].get('evidence', {}).get('policy_id') != POLICY:
        raise ValueError('Current agent-owned sourcing context is required')
    return copy.deepcopy(rows[0]['evidence'])


def decision(population, proposals, sources, evaluator, input_hashes, weight):
    """Validate bookkeeping, never reinterpret the agent's source semantics."""
    names = [u['id'] for u in population]
    members = [m for u in population for m in u['members']]
    if len(names) != len(set(names)) or len(members) != len(set(members)):
        raise ValueError('Duplicate purchased-unit identity/member')
    ids = [r['unit'] for r in proposals]
    if len(ids) != len(names) or set(ids) != set(names) or len(ids) != len(set(ids)):
        raise ValueError('Exactly one sourcing decision per original purchased unit required')
    by_id = {r['unit']: r for r in proposals}
    units = []
    for p in population:
        row = by_id[p['id']]
        if row['outcome'] not in OUTCOMES or not row['reason'].strip():
            raise ValueError('Sourcing outcome and precise reason required')
        citations = row['evidence_ids']
        if len(citations) != len(set(citations)) or not set(citations) <= set(sources):
            raise ValueError('Source citation must identify evidence actually obtained in this session')
        if row['outcome'] in ('MATCH', 'MISMATCH') and not any(sources[k].get('status') == 'FETCHED' for k in citations):
            raise ValueError('Match/mismatch requires retrieved evidence; otherwise use UNVERIFIED')
        units.append(dict(unit=p['id'], item_id=p['item_id'], members=p['members'],
            outcome={'MATCH':'VERIFIED_MATCH','MISMATCH':'VERIFIED_MISMATCH','UNVERIFIED':'UNVERIFIED_POLICY_ZERO'}[row['outcome']],
            credit=int(row['outcome'] == 'MATCH'), maximum_credit=1, reason=row['reason'],
            evidence_ids=citations, decision_basis='EVALUATOR_AGENT',
            source_evidence_sha256={k:digest(sources[k]) for k in citations}))
    def subtotal(rows):
        n=len(rows); passed=sum(r['credit'] for r in rows)
        percentage=100*passed/n if n else 100.
        return dict(total_units=n, credited_units=passed, zero_credit_units=n-passed,
            unresolved_units=0, percentage=percentage, percentage_bounds=[percentage,percentage])
    totals=subtotal(units); points=weight*totals['credited_units']/totals['total_units'] if units else weight
    credit=dict(rule=POLICY, population='purchased_units_excluding_supplied_items', **totals,
        items=[dict(item_id=k, **subtotal([r for r in units if r['item_id']==k])) for k in sorted({u['item_id'] for u in units})],
        units=units, maximum_points=weight, points=points, points_bounds=[points,points],
        full_sourcing_pass=all(r['credit']==1 for r in units),
        evaluator=copy.deepcopy(evaluator), input_hashes=copy.deepcopy(input_hashes),
        authority='AGENT_JUDGMENT_NOT_PROGRAMMATIC_PRODUCT_VERIFICATION')
    evidence=dict(policy_id=POLICY, sourcing_population=copy.deepcopy(population), sourcing_credit=credit,
        failures=[dict(unit=r['unit'],reason=r['reason'],outcome=r['outcome'],evidence_ids=r['evidence_ids']) for r in units if not r['credit']], gaps=[])
    return dict(id='SRC-01', status='DECIDED', verdict='YES' if credit['full_sourcing_pass'] else 'NO',
        points=points, decision_basis='EVALUATOR_AGENT', sourcing_credit=credit,
        evidence=dict(obligations=['catalog'], details=evidence))


def apply(raw, row, criteria):
    """Replace only SRC-01 and recompute the existing weighted sum/feasibility."""
    result=copy.deepcopy(raw)
    report=result.get('benchmark_report', {})
    existing=report.get('criteria', [])
    if len(existing)!=len(criteria) or {r['id'] for r in existing}!=set(criteria):
        raise ValueError('Complete fixed criterion population required before sourcing submission')
    if row['id']!='SRC-01':raise ValueError('Sourcing cannot override another criterion')
    other_before=[r for r in existing if r['id']!='SRC-01']
    report.pop('pending_criteria',None)
    report['criteria']=[copy.deepcopy(row) if r['id']=='SRC-01' else r for r in existing]
    for job in result.get('results', []):
        if job['id']=='catalog':
            job.update(status='DECIDED', verdict=row['verdict'], decision_basis='EVALUATOR_AGENT', evidence=copy.deepcopy(row['evidence']['details']))
            job.pop('reason',None); job.pop('error',None)
    errors=[e for e in report.get('errors', []) if e.get('criterion')!='SRC-01']
    for r in other_before:
        if r.get('status')!='DECIDED' and not any(e.get('criterion')==r['id'] for e in errors):
            errors.append(dict(criterion=r['id'], reason='Independent criterion remains incomplete'))
    jobs=result.get('results', [])
    ids=[j.get('id') for j in jobs]
    obligation_coverage=(bool(ids) and len(ids)==len(set(ids))
        and ids==result.get('expected_obligations')==result.get('checked_obligations')
        and all(j.get('status')=='DECIDED' and j.get('verdict') in ('YES','NO')
                and not j.get('error') for j in jobs)
        and not result.get('capability_errors'))
    if not obligation_coverage:
        errors.append(dict(criterion=None, reason='Incomplete or inconsistent checked-obligation coverage after sourcing'))
    report['complete_coverage']=not errors and all(r.get('status')=='DECIDED' for r in report['criteria'])
    result['complete_coverage']=report['complete_coverage']
    if 'evaluator_errors' in result:
        result['evaluator_errors']=[e for e in result['evaluator_errors'] if e!='catalog']
        if result['evaluator_errors']:
            errors.append(dict(criterion=None,reason='Independent evaluator errors remain'))
            report['complete_coverage']=result['complete_coverage']=False
    if errors:
        # Sourcing cannot erase an already verified mechanical failure. A new
        # validated sourcing NO can likewise establish infeasibility, while
        # unfinished independent measurements keep the exact score unknown.
        source_failed=(row.get('status')=='DECIDED' and row.get('verdict')=='NO'
                       and bool(row.get('evidence')) and not row.get('error'))
        known_failure=report.get('feasible') is False or source_failed
        report.update(status='EVALUATOR_ERROR', score=None,
                      feasible=False if known_failure else None, errors=errors)
        if source_failed:
            report['known_failed_criteria']=sorted(set(report.get('known_failed_criteria',[]))|{'SRC-01'})
    else:
        values=[]
        for r in report['criteria']:
            key=r['id']; weight=criteria[key]['weight']
            value=r.get('points') if key.startswith('SO-') or key in ('FR-02','MF-01','SRC-01') else weight if r['verdict']=='YES' else 0
            if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not 0<=value<=weight:
                raise ValueError('Invalid existing criterion arithmetic: '+key)
            values.append(value)
        report.update(status='COMPLETE', score=math.fsum(values), feasible=all(r['verdict']=='YES' for r in report['criteria']))
        report.pop('errors',None)
    result['status']=report['status']; result['benchmark_report']=report
    assert other_before==[r for r in result['benchmark_report']['criteria'] if r['id']!='SRC-01']
    return result


def mark_pending(raw):
    """An expected agent handoff is not an evaluator implementation failure."""
    catalog=next((r for r in raw.get('results',[]) if r.get('id')=='catalog'),None)
    if not catalog or catalog.get('status')!='PENDING_AGENT':return raw
    report=raw.get('benchmark_report')
    if not report:return raw
    for row in report.get('criteria',[]):
        if row['id']=='SRC-01':
            row.update(status='PENDING_AGENT',verdict=None,points=None,decision_basis='AWAITING_EVALUATOR_AGENT')
    errors=[e for e in report.get('errors',[]) if e.get('criterion')!='SRC-01']
    report['pending_criteria']=['SRC-01']
    report['errors']=errors
    if not errors:
        report.update(status='AWAITING_AGENT',score=None,feasible=False if report.get('feasible') is False else None)
        raw['status']='AWAITING_AGENT'
    return raw
