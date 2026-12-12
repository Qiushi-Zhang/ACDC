"""Exact guards for the sole implemented independent catalog-job rerun."""


def catalog_jobs(prior,compiled,code,legacy,scope,development=None):
    if compiled.get('status')!='READY' or prior.get('status')=='REJECTED_INPUT' or prior.get('scope')!=scope or prior.get('code_binding')!=code or prior.get('input_hashes')!=compiled.get('input_hashes') or prior.get('legacy_binding')!=legacy or prior.get('source_unchanged') is not True:
        raise ValueError('Prior code/input/runtime/scope binding does not match this execution')
    if prior.get('development_supervisor_binding',{})!=(development or {}):raise ValueError('Development evidence-consumer binding changed')
    expected=[j['id'] for j in compiled.get('jobs',[])]
    if len(expected)!=len(set(expected)) or prior.get('expected_obligations')!=expected or [r.get('id') for r in prior.get('results',[])]!=expected:raise ValueError('Prior complete obligation identity/order required')
    selected=[j['id'] for j in compiled['jobs'] if j['method']=='catalog']
    if len(selected)!=1:raise ValueError('Exactly one independent catalog obligation required')
    return selected
