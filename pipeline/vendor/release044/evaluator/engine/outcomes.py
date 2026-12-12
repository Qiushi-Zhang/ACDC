"""Engineering answers are separate from contract and execution outcomes."""
def answer(verdict, predicate, evidence):
    assert verdict in ('YES', 'NO') and evidence
    return dict(category='ENGINEERING', verdict=verdict, predicate=predicate, evidence=evidence)

def unavailable(category, predicate, evidence):
    assert category in ('SUBMISSION_ERROR', 'PIPELINE_GAP', 'EXECUTION_ERROR')
    return dict(category=category, verdict=None, predicate=predicate, evidence=evidence)

def guarded(predicate, fn):
    try:
        return fn()
    except Exception as exc:
        return unavailable('EXECUTION_ERROR', predicate, dict(error=type(exc).__name__, message=str(exc)))

def aggregate(required, results):
    """A witnessed failure may coexist with incomplete coverage; never hide either."""
    byid={r['predicate']:r for r in results}
    if len(byid)!=len(results):
        return unavailable('EXECUTION_ERROR','whole_pipeline',{'reason':'Duplicate predicate results'})
    missing=sorted(set(required)-set(byid))
    incomplete=missing+[k for k in required if k in byid and byid[k]['category']!='ENGINEERING']
    failures=[k for k in required if k in byid and byid[k]['verdict']=='NO']
    complete=not incomplete
    return dict(category='ENGINEERING' if complete else 'PIPELINE_GAP',
                verdict=('NO' if failures else 'YES') if complete else None,
                predicate='whole_pipeline',coverage_complete=complete,
                demonstrated_failures=failures,unvisited=missing,incomplete=incomplete,results=results)


def reraise_protected(exc):
    """Integrity/accounting/cancellation exceptions are not ordinary job errors."""
    protected={'AccountingFault','SpendLimit','IntegrityFailure','Cancelled','KeyboardInterrupt','SystemExit'}
    if any(c.__name__ in protected for c in type(exc).__mro__) or str(exc).startswith('INTEGRITY_HALT'):
        raise exc


class IntegrityFailure(RuntimeError):
    """Protected mutation of a shared evaluator-owned input object."""
