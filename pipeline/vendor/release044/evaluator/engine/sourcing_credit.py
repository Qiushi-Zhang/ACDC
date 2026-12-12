"""Separate sourcing percentage from evaluator-owned purchased-unit checks.

One purchased unit counts once (a bearing's two rings are one unit). Wrong
units earn zero; they cannot erase another unit's verified credit. Its weighted contribution follows the versioned benchmark profile. Missing evidence
and evaluator errors are not converted into verified mismatches here.
"""
import hashlib
import json
import math

RULE = 'purchased-unit-sourcing-percentage-v1'
from registry import CRITERIA


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False).encode()).hexdigest()


def certificate(population, evidence):
    names = [u['id'] for u in population]
    if len(names) != len(set(names)) or any(not isinstance(n, str) or not n for n in names):
        raise ValueError('Invalid purchased-unit credit population')
    facts = evidence.get('units', {})
    if set(facts) - set(names):
        raise ValueError('Unexpected sourced unit outside admitted population')
    members = [n for u in population for n in u['members']]
    if len(members) != len(set(members)):
        raise ValueError('Purchased members counted more than once')
    checks = {k: evidence.get(k, []) for k in ('failures', 'gaps', 'input_errors', 'source_policy_zeros')}
    for rows in checks.values():
        if any(r.get('unit') is not None and r['unit'] not in names for r in rows):
            raise ValueError('Credit evidence refers to an unknown purchased unit')
    def relevant(row, unit):
        return (row.get('unit') == unit['id'] if row.get('unit') is not None else
                row.get('item_id') == unit['item_id'] if row.get('item_id') is not None else True)
    units = []
    for u in population:
        local = {k: [r for r in rows if relevant(r, u)] for k, rows in checks.items()}
        f = facts.get(u['id'])
        if f is not None and f.get('unit') != u:
            raise ValueError('Purchased-unit evidence binding changed')
        complete = bool(f and f.get('binding') and f.get('cad_dimensions') and
                        all(k in f.get('dimensions', {}) for k in f['cad_dimensions']))
        if local['input_errors']:
            state, credit = 'INVALID_INPUT', None
        elif local['failures']:
            state, credit = 'VERIFIED_MISMATCH', 0
        elif local['source_policy_zeros']:
            if any(r.get('policy_id')!='bounded-unverified-sourcing-zero-v1' for r in local['source_policy_zeros']):raise ValueError('Unknown source zero policy')
            state,credit='UNVERIFIED_POLICY_ZERO',0
        elif local['gaps'] or not complete:
            state, credit = 'UNRESOLVED', None
        else:
            state, credit = 'VERIFIED_MATCH', 1
        units.append(dict(unit=u['id'], item_id=u['item_id'], members=u['members'],
                          outcome=state, credit=credit, maximum_credit=1,
                          evidence=local, verified_facts_sha256=digest(f) if f else None))
    def summary(rows):
        n = len(rows); passed = sum(r['credit'] == 1 for r in rows)
        failed = sum(r['credit'] == 0 for r in rows); unresolved = n - passed - failed
        return dict(total_units=n, credited_units=passed, zero_credit_units=failed,
                    unresolved_units=unresolved,
                    percentage=100 * passed / n if n and not unresolved else None,
                    percentage_bounds=[100 * passed / n, 100 * (passed + unresolved) / n] if n else [None, None])
    items = [dict(item_id=item, **summary([r for r in units if r['item_id'] == item]))
             for item in sorted({u['item_id'] for u in population})]
    totals=summary(units);weight=CRITERIA['SRC-01']['weight']
    return dict(rule=RULE, population='purchased_units_excluding_supplied_items',
                source_sha256=digest(dict(population=population, evidence=evidence)),
                **totals, items=items, units=units, maximum_points=weight,
                points=weight*totals['percentage']/100 if totals['percentage'] is not None else None,
                points_bounds=[weight*x/100 if x is not None else None for x in totals['percentage_bounds']],
                full_sourcing_pass=bool(units) and all(r['credit'] == 1 for r in units))


def validate(row):
    evidence=dict(row['evidence']['details'])
    supplied=evidence.pop('sourcing_credit')
    expected=certificate(evidence['sourcing_population'],evidence)
    points=row.get('points')
    if points is not None and (isinstance(points,bool) or not isinstance(points,(int,float)) or not math.isfinite(points)):
        raise ValueError('Invalid sourcing points')
    if digest(supplied)!=digest(expected) or digest(row.get('sourcing_credit'))!=digest(expected) or points!=expected['points']:
        raise ValueError('Sourcing credit evidence or arithmetic mismatch')
    if row.get('verdict')=='YES' and not expected['full_sourcing_pass']:
        raise ValueError('Sourcing pass contradicts purchased-unit evidence')
    return expected['points']
