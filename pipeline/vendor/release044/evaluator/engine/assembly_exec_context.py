"""Fresh CAD context bound to the same immutable source and compiled contract.

Reimporting immutable STEP avoids inheriting native worker-pool state after fork.
The worker uses exactly the same adapters/predicates and indexed source faces.
"""
from pathlib import Path

def factory(initial):
    from mechascent.files import tree,digest
    from mechascent.release import imports,verify
    imports()
    import bootstrap
    bootstrap.activate()
    from compiler import compile_submission
    from mechascent.harness_engine import context
    from outcomes import IntegrityFailure
    from adapters import assembly_state,_assembly_step
    from logical_inventory import physical_plan
    source=Path(initial['source']);output=Path(initial['output'])
    if tree(source)!=initial['input_hashes'] or verify()!=initial['release']:
        raise IntegrityFailure('INTEGRITY_HALT assembly worker source binding')
    compiled=compile_submission(source,'benchmark')
    if digest(compiled['documents'])!=initial['documents_sha256']:
        raise IntegrityFailure('INTEGRITY_HALT assembly worker contract differs')
    ctx,rejected=context(source,output,compiled,{})
    if rejected or ctx is None:
        raise IntegrityFailure('INTEGRITY_HALT assembly worker source admission differs')
    state=assembly_state(ctx,{})
    si=ctx['documents']['structural_interfaces.json']
    plan=physical_plan(ctx['documents']['assembly_plan.json'],si.get('nominal_inserts',[]))
    if state!=initial['state'] or plan!=initial['plan']:
        raise IntegrityFailure('INTEGRITY_HALT assembly worker initial state differs')
    contacts={x['id']:x for x in si['connections']}
    coupled={x['operation']:x for x in ctx['documents'].get('_nominal_extensions',{}).get('coupled_ring_installations',[])}
    operations={x['id']:x for x in plan['operations']}
    def calculate(op,before,completed,recovered):
        if operations.get(op['id'])!=op:
            raise IntegrityFailure('INTEGRITY_HALT assembly operation differs from contract')
        return _assembly_step(ctx,state,plan,contacts,coupled,operations,op,before,completed,recovered)
    return calculate
