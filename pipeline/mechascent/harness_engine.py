"""Credential-free tool boundary around unchanged release044 algorithms.

The coordinator selects groups; this module owns dependency closure, complete
obligation populations, exact input bindings, evidence and numerical scoring.
"""
from .attempt_outcomes import IntegrityFailure
import copy
import importlib
import json
import os
import signal
import subprocess
import time
from pathlib import Path

from .config import read
from .files import tree, digest, write
from .release import imports, verify, SOURCE

GROUP_METHODS = {
    'dimensions': {'inventory', 'envelope'},
    'interfaces': {'nominal_receiver', 'installed_thread', 'screw_head', 'local_clamp',
                   'interference_compatibility', 'output_inserts'},
    'support': {'bearing_support'}, 'transmission': {'transmission'},
    'assembly': {'assembly_state', 'assembly_translation', 'assembly_tools', 'driver', 'external_mounting'},
    'manufacturing': {'manufacturing'}, 'fem': {'all_component_static_strength'},
    'catalog': {'catalog'}, 'metrics': {'metrics'},
}


def closure(group, compiled):
    """Select original jobs, never a reduced physical model or displacement set."""
    from fem_adapter import FEM_READINESS_METHODS
    if group == 'all':
        return {j['id'] for j in compiled['jobs']}
    selected = set(GROUP_METHODS[group]) | {'assembly_state'}
    if 'all_component_static_strength' in selected:
        selected |= FEM_READINESS_METHODS
    if selected & {'metrics', 'transmission'}:
        selected |= {'inventory', 'bearing_support', 'transmission'}
    if 'bearing_support' in selected:
        selected |= GROUP_METHODS['interfaces'] | {'inventory', 'external_mounting'}
    if selected & {'manufacturing', 'catalog', 'metrics'}:
        selected.add('inventory')
    return {j['id'] for j in compiled['jobs'] if j['method'] in selected}


def execute_one(ctx, job):
    """Identical ENGINEERING / policy-zero interpretation to execution.py.

All actual handlers and both policy validators are imported unchanged. This
extension adds incremental dispatch, not new engineering predicates.
"""
    from registry import METHODS
    from assembly_failure_policy import valid_result
    from fem_outcome_policy import valid_result as valid_fem_zero
    start = time.monotonic()
    try:
        if job['method'] == 'catalog':
            from .agent_sourcing import pending
            return pending(ctx, job)
        module, name = METHODS[job['method']]['handler'].split(':')
        result = getattr(importlib.import_module(module), name)(ctx, job['arguments'])
        if result.get('category') == 'ENGINEERING' and result.get('verdict') in ('YES', 'NO') and result.get('evidence'):
            row = dict(status='DECIDED', verdict=result['verdict'], evidence=result['evidence'])
        elif valid_fem_zero(ctx, job, result):
            row = dict(status='DECIDED', verdict='NO', evidence=result['evidence'], decision_basis='BENCHMARK_POLICY',
                       physical_strength_verdict=None, fem_execution=result['evidence']['fem_execution'], policy_id=result['evidence']['policy_id'])
        elif valid_result(ctx, job, result):
            row = dict(status='DECIDED', verdict='NO', evidence=result['evidence'], decision_basis='BENCHMARK_POLICY',
                       physical_strength_verdict=None, fem_execution='NOT_RUN_ASSEMBLY_FAILURE')
        elif result.get('category') == 'SUBMISSION_NAMING_ERROR':
            row = dict(status='SUBMISSION_NAMING_ERROR', verdict=None, evidence=result,
                       reason='Exact published identifier required; scoped policy scoring follows')
        elif result.get('category') == 'SUBMISSION_ERROR':
            row = dict(status='SUBMISSION_ERROR', verdict=None, evidence=result, reason='Scoped submission violation; independent checks continue')
        else:
            row = dict(status='EVALUATOR_ERROR', verdict=None, evidence=result,
                       reason='Engineering tool did not produce a complete supported result')
    except Exception as exc:
        from outcomes import reraise_protected
        reraise_protected(exc)
        row = dict(status='EVALUATOR_ERROR', verdict=None, error=type(exc).__name__, reason=str(exc))
    return dict(row, id=job['id'], method=job['method'], source_path=job['source_path'], elapsed_seconds=time.monotonic()-start)


def context(source, output, compiled, previous):
    import bootstrap
    bootstrap.activate()
    from cad import objects
    from worker import code_binding
    docs = compiled['documents']
    shapes = objects(source/'assembly.step')
    if set(shapes) != {r['instance_id'] for r in docs['design_manifest.json']['instances']}:
        return None, dict(status='REJECTED_INPUT', issues=[dict(reason='STEP/manifest inventory mismatch', missing_from_step=sorted({r['instance_id'] for r in docs['design_manifest.json']['instances']}-set(shapes)), extra_in_step=sorted(set(shapes)-{r['instance_id'] for r in docs['design_manifest.json']['instances']}), step_occurrences=len(shapes), manifest_occurrences=len(docs['design_manifest.json']['instances']))])
    resources = docs['assembly_plan.json'].get('resources', [])
    fixtures = objects(source/'assembly_fixtures.step') if resources else {}
    external = objects(source/'external_mounting.step')
    if set(fixtures) != set(resources) or set(shapes)&set(fixtures) or (set(shapes)|set(fixtures))&set(external):
        return None, dict(status='REJECTED_INPUT', issues=[dict(reason='Fixture inventory mismatch')])
    shapes.update(fixtures); shapes.update(external)
    invalid = []
    def refs(value):
        if isinstance(value, str) and ':Face' in value:
            try:
                n, i = value.rsplit(':Face', 1)
                if n not in shapes or not 1 <= int(i) <= len(shapes[n].Faces): invalid.append(value)
            except ValueError:
                invalid.append(value)
        elif isinstance(value, list):
            for v in value: refs(v)
        elif isinstance(value, dict):
            for v in value.values(): refs(v)
    for job in compiled['jobs']: refs(job['arguments'])
    refs(docs.get('contract_extensions.json', {})); refs(docs['external_mounting.json'])
    if invalid:
        return None, dict(status='REJECTED_INPUT', issues=[dict(reason='Original CAD face outside inventory', references=sorted(set(invalid)))])
    ctx = dict(source=source, output=output, shapes=shapes, documents=docs, compiled=compiled, scope='benchmark',
               catalog=None, code_binding=code_binding(), job_results=copy.deepcopy(previous))
    strength = previous.get('all_component_static_strength', {})
    if strength.get('evidence', {}).get('policy_id') == 'unevaluable-fem-zero-v1':
        ctx['_current_fem_zero_receipt'] = copy.deepcopy(strength['evidence'])
    from typed_contract import validate_geometry
    issues=validate_geometry(ctx)
    write(output/'geometry_admission.json',dict(issues=issues,bearing_proxies=ctx.get('_bearing_proxy_geometry',[])))
    if issues:return None,dict(status='REJECTED_INPUT',issues=issues)
    return ctx, None


def run(control):
    imports()
    import bootstrap
    bootstrap.activate()
    from compiler import compile_submission
    from registry import CRITERIA
    source, root = Path(control['source']), Path(control['case_root'])
    if tree(source) != control['input_hashes']:
        raise IntegrityFailure('Tool input binding changed')
    bound = verify()
    action, args = control['tool'], control['arguments']
    if action == 'sourcing_measurements':
        from cad import objects
        from turned_dimensions import measure as turned
        from countersunk_dimensions import measure as countersunk
        shapes=objects(source/'assembly.step')
        ext=objects(source/'external_mounting.step')
        if set(shapes)&set(ext):raise ValueError('Duplicate external occurrence')
        shapes.update(ext)
        result=dict(status='MEASURED',measurements={n:dict(turned=turned(shapes[n]),countersunk=countersunk(shapes[n])) for n in args['members'] if n in shapes})
    elif action in ('inspect_body', 'inspect_pair'):
        from cad import objects
        from .cad_information import measure
        shapes = objects(source/'assembly.step')
        result = measure(dict(shapes=shapes), dict(tool=action, arguments=args))
    else:
        from .design_restrictions import check as check_design_restrictions
        policy_rejection=check_design_restrictions(source)
        if policy_rejection:
            write(root/'design_policy_rejection.json',policy_rejection)
            if tree(source)!=control['input_hashes'] or verify()!=bound:raise IntegrityFailure('Source or engine changed during policy admission')
            policy_rejection['binding']=dict(inputs=control['input_hashes'],release=bound,tool=action,arguments_sha256=digest(args))
            return policy_rejection
        compiled = compile_submission(source, 'benchmark')
        from .capability_dependencies import can_attempt,blockers,blocked_row
        if action == 'prepare_checks':
            result = {k:v for k,v in compiled.items() if k != 'documents'}
            result['independent_checks_available'] = can_attempt(compiled)
            result['groups'] = {g: sorted(closure(g, compiled)) for g in GROUP_METHODS} if can_attempt(compiled) else {}
        elif action in ('run_checks', 'refresh_catalog'):
            if not can_attempt(compiled):
                result = {k:v for k,v in compiled.items() if k != 'documents'}
            else:
                state_file = root/'engine_state.json'
                state = read(state_file) if state_file.exists() else dict(input_hashes=control['input_hashes'], release=bound, results={}, execution_order=[])
                if state['input_hashes'] != control['input_hashes'] or state['release'] != bound:
                    raise IntegrityFailure('Cached engine evidence binding changed')
                out = root/'engineering'; out.mkdir(exist_ok=True)
                ctx, rejected = context(source, out, compiled, state['results'])
                if ctx is not None and (root/'catalog/complete.json').exists():
                    ctx['catalog'] = root/'catalog'
                if rejected:
                    result = rejected
                else:
                    from execution import execution_plan
                    group = args.get('group', 'catalog')
                    selected = closure(group, compiled); executed = []; cached = []
                    if action == 'refresh_catalog':
                        if ctx['catalog'] is None: raise ValueError('No independently published catalog')
                        catalog_hash = digest(tree(root/'catalog'))
                        if state.get('catalog_sha256') != catalog_hash:
                            for job in compiled['jobs']:
                                if job['method'] == 'catalog':
                                    state['results'].pop(job['id'], None); ctx['job_results'].pop(job['id'], None)
                            state['catalog_sha256'] = catalog_hash
                    # The original state admission always precedes mechanical work.
                    jobs = sorted(execution_plan(compiled), key=lambda j: j['id'] != 'assembly_state')
                    for job in jobs:
                        if job['id'] not in selected: continue
                        if job['id'] in state['results']:
                            cached.append(job['id'])
                        else:
                            gaps = blockers(compiled, job)
                            row = blocked_row(job, gaps) if gaps else execute_one(ctx, job)
                            state['results'][job['id']] = row; ctx['job_results'][job['id']] = row
                            state['execution_order'].append(job['id']); executed.append(job['id'])
                            write(out/'progress.json', dict(status='RUNNING', group=group, id=job['id'], method=job['method']))
                            write(state_file, state)
                            write(out/'obligations'/(str(compiled['jobs'].index(job)).zfill(4)+'.json'), row)
                            from .engineering_checkpoint import save as save_checkpoint
                            save_checkpoint(root/'engineering_report.json',compiled,state,ctx,
                                            dict(inputs=control['input_hashes'],release=bound,tool=action,arguments_sha256=digest(args)))
                        row = state['results'][job['id']]
                        # Runtime failures stay local; every independent obligation runs.
                    rows = [state['results'][j['id']] for j in compiled['jobs'] if j['id'] in state['results']]
                    reject = None  # Global schema/identity rejection occurred before dispatch.
                    result = dict(status='REJECTED_INPUT' if reject else 'PARTIAL', results=rows, expected_obligations=[j['id'] for j in compiled['jobs']],
                                  checked_obligations=[r['id'] for r in rows], executed_jobs=executed, cached_jobs=cached,
                                  execution_order=state['execution_order'], criteria_ids=list(CRITERIA),
                                  capability_errors=compiled.get('capability_errors',[]))
                    if reject:
                        result['issues'] = reject['evidence'].get('evidence') or [dict(reason=reject['reason'])]
                        if isinstance(result['issues'], dict) and 'issues' not in result['issues']:
                            result['issues'] = [result['issues']]
                    if not reject and len(rows) == len(compiled['jobs']):
                        from benchmark_score import assemble
                        raw = dict(scope='benchmark', results=rows)
                        report = assemble(raw, ctx)
                        result['benchmark_report'] = report
                        result['status'] = 'COMPLETE' if report['status'] == 'COMPLETE' else 'EVALUATOR_ERROR'
                    from .agent_sourcing import mark_pending
                    result=mark_pending(result)
                    write(root/'engineering_report.json', result)
        else:
            raise ValueError('Unknown engine tool')
    if tree(source) != control['input_hashes'] or verify() != bound:
        raise IntegrityFailure('Source or engine changed during tool call')
    result['binding'] = dict(inputs=control['input_hashes'], release=bound, tool=action, arguments_sha256=digest(args))
    return result


def dispatch(source, case_root, folder, name, args, deadline):
    """Bounded original-CAD process. No credentials, network client or shell tool."""
    from .runtime import CANONICAL
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=False)
    control = dict(source=str(Path(source).resolve()), case_root=str(Path(case_root).resolve()), tool=name,
                   arguments=args, input_hashes=tree(source))
    write(folder/'request.json', control)
    runtime = Path(CANONICAL['freecad'])
    env = dict(PATH='/usr/bin:/bin', PYTHONPATH=':'.join([str(Path(__file__).resolve().parents[1]), str(runtime/'usr/lib'),
        str(SOURCE), str(SOURCE/'evaluator/engine'), CANONICAL['baseline'], CANONICAL['baseline']+'/helpers']),
        PYTHONDONTWRITEBYTECODE='1', QT_QPA_PLATFORM='offscreen', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
        XDG_CACHE_HOME=str(folder/'cache'), XDG_CONFIG_HOME=str(folder/'config'), TMPDIR=str(folder))
    remaining = deadline-time.monotonic()
    if remaining <= 0: raise TimeoutError('Engineering deadline before dispatch')
    cmd = [str(runtime/'AppRun'), 'python', '-m', 'mechascent.harness_engine', str(folder/'request.json')]
    with (folder/'worker.log').open('w') as log:
        process = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try: process.wait(timeout=remaining)
        except BaseException:
            if process.poll() is None: os.killpg(process.pid, signal.SIGKILL)
            process.wait(); raise
    if process.returncode: raise RuntimeError('Engineering child failed; original log retained')
    return read(folder/'response.json')


if __name__ == '__main__':
    import sys
    request = read(sys.argv[1])
    try:
        response = run(request)
    except Exception as exc:
        response = dict(status='EVALUATOR_ERROR', error_type=type(exc).__name__, reason=str(exc), score=None,
                        binding=dict(inputs=request['input_hashes'], tool=request['tool'], arguments_sha256=digest(request['arguments']), release=verify()))
    write(Path(sys.argv[1]).with_name('response.json'), response)
