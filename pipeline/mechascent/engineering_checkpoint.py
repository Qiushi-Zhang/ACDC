"""Bound incremental scoring over the full obligation population; no new CAD work."""
import copy
from .files import write
from .attempt_outcomes import IntegrityFailure


def save(path, compiled, state, ctx, binding, assemble=None):
    from .attempt_outcomes import protected
    if state.get('input_hashes') != binding['inputs'] or state.get('release') != binding['release']:
        raise IntegrityFailure('Engineering checkpoint binding changed')
    rows=[]
    for job in compiled['jobs']:
        row=state['results'].get(job['id'])
        if row is None:
            row=dict(id=job['id'],method=job['method'],status='NOT_EVALUATED',verdict=None,
                     evidence={'reason':'Obligation has not completed; no credit inferred'})
        if protected(row):raise IntegrityFailure('Protected failure in engineering checkpoint')
        rows.append(copy.deepcopy(row))
    raw=dict(status='EVALUATOR_ERROR',scope=compiled.get('scope','benchmark'),results=rows,
             expected_obligations=[j['id'] for j in compiled['jobs']],
             checked_obligations=[j['id'] for j in compiled['jobs'] if j['id'] in state['results']],
             binding=copy.deepcopy(binding),incremental_checkpoint=True)
    if assemble is None:
        from benchmark_score import assemble
    try:
        raw['benchmark_report']=assemble(raw,ctx)
    except Exception as exc:
        from outcomes import reraise_protected
        reraise_protected(exc)
        # Retain the last complete bound projection when finalization itself fails.
        write(path.with_name('checkpoint_failure.json'),dict(error_type=type(exc).__name__,reason=str(exc),binding=binding))
        return False
    write(path,raw)
    return True
