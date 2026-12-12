"""Deterministic mechanical evaluation; the sole model boundary is SRC-01."""
import time
from pathlib import Path
from .files import write

def evaluate(source,output,config,api=None,keys=None,local_only=False,backend=None):
    from .harness import Harness
    from .sourcing_route import finish_if_ready
    from .release import imports
    imports()
    h=Harness(source,output,config,time.monotonic()+config['evaluator']['seconds'],backend=backend,api=api,keys=keys)
    usage=dict(input=0,cached_input=0,output=0)
    try:
        if not (Path(source)/'submission_contract.json').is_file():
            h.raw=dict(status='REJECTED_INPUT',issues=[dict(path='submission_contract.json',reason='Strict typed contract170 is mandatory; no name guessing or legacy fallback')])
            return h.finish('Required typed submission contract absent.')
        # Empty normalization list means byte-identical view. No agent can
        # change types, constraints, connection identities or selected geometry.
        h.call('prepare_checks',{'normalizations':[]})
        if h.raw.get('status')=='READY' or h.raw.get('independent_checks_available') is True:
            h.call('run_checks',{'group':'all'})
        write(h.output/'usage.json',dict(usage=usage,agent_calls=0,mechanical_agent_calls=0))
        if local_only:
            # Expose the honest 16-criterion offline report. Missing sourcing is
            # not manufactured into a score or disguised as completed sourcing.
            from .harness import report_from_raw
            report=report_from_raw(h.raw,h.criteria)
            report.update(schema='mechascent-typed-evaluation-v1',mechanical_agent_calls=0,paid_calls=0,
                          input_hashes=h.before,release=h.binding,elapsed_seconds=time.monotonic()-h.started)
            write(h.output/'engineering_report.json',h.raw);write(h.output/'result.json',report)
            h.integrity();return report
        if any(r.get('id')=='catalog' and r.get('status')=='PENDING_AGENT' for r in h.raw.get('results',[])):
            if api is None or keys is None:raise ValueError('Sourcing agent transport required; use local_only for offline mechanical audit')
            result=finish_if_ready(h,usage)
            if result is not None:
                result.update(schema='mechascent-typed-evaluation-v1',mechanical_agent_calls=0)
                write(h.output/'result.json',result);return result
            return h.finish('Mechanical error retained; no mechanical interpretation agent is permitted.',
                            dict(stage='mechanical',reason='Mechanical result unavailable for sourcing route'))
        result=h.finish('Deterministic evaluation finished; no mechanical agent calls.')
        result.update(schema='mechascent-typed-evaluation-v1',mechanical_agent_calls=0)
        write(h.output/'result.json',result);return result
    except Exception as exc:
        write(h.output/'failure.json',dict(status='EVALUATOR_ERROR',score=None,stage='typed_programmatic',
              error_type=type(exc).__name__,reason=str(exc),mechanical_agent_calls=0))
        raise
