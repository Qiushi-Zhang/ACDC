"""Route the remaining SRC-01 task to the unchanged, validated focused session."""
from .attempt_outcomes import IntegrityFailure
import copy
from .files import write,sha
from .config import read

MODE='focused-public-web-v1'
SOURCE_TOOLS={'research_catalog','read_source','submit_sourcing_result'}

def enabled(config):
    return config.get('sourcing_mode')==MODE

def ready(harness):
    raw=harness.raw
    if not enabled(harness.config) or raw.get('status') not in ('AWAITING_AGENT','EVALUATOR_ERROR'):return False
    rows=raw.get('benchmark_report',{}).get('criteria',[])
    if len(rows)!=len(harness.criteria) or {r['id'] for r in rows}!=set(harness.criteria):return False
    results=raw.get('results',[])
    if raw.get('error_type'):return False
    # Allow a bounded, job-local numerical failure without waiving faults in
    # shared inputs, inventory, the catalog, or the evaluator process itself.
    if any(r.get('error') and
           (r.get('status')!='EVALUATOR_ERROR' or r.get('error') not in ('ArithmeticError','MotionNumericalGap')
            or r.get('method') in ('catalog','inventory') or not r.get('id'))
           for r in results):return False
    if raw.get('status')=='AWAITING_AGENT' and not all(r.get('status')=='DECIDED' for r in rows if r['id']!='SRC-01'):return False
    if raw.get('status')=='EVALUATOR_ERROR':
        if set(raw.get('checked_obligations',[]))!=set(raw.get('expected_obligations',[])) or not raw.get('expected_obligations'):return False
        if any(r.get('status') not in ('DECIDED','PENDING_AGENT','EVALUATOR_ERROR','SUBMISSION_ERROR') for r in raw.get('results',[])):return False
    if any(r.get('status')=='SUBMISSION_ERROR' for r in results) and not any(r.get('id')=='inventory' and r.get('status')=='DECIDED' for r in results):return False
    return (any(r['id']=='SRC-01' and r.get('status')=='PENDING_AGENT' for r in rows)
        and any(r.get('id')=='catalog' and r.get('status')=='PENDING_AGENT' for r in results)
        and (not any(r.get('error') for r in results)
             or any(r.get('id')=='inventory' and r.get('status')=='DECIDED' for r in results)))

def finish_if_ready(harness,usage):
    if not ready(harness):return None
    from .sourcing_session import evaluate
    harness.integrity()
    spec=harness.config['evaluator'];caps=harness.config['agent_harness']
    limits=dict(api_calls=caps['max_agent_calls']-harness.agent_calls,
        actions=caps['max_tool_calls']-harness.tool_calls,
        gross_tokens=spec['gross_tokens']-usage['input']-usage['output'],
        effective_tokens=spec['effective_tokens']-usage['input']+usage['cached_input']-usage['output'],
        max_output_tokens=spec['max_output_tokens'])
    if any(limits[k]<=0 for k in ('api_calls','actions','gross_tokens','effective_tokens')):
        raise TimeoutError('No remaining evaluation budget for sourcing')
    before=copy.deepcopy([r for r in harness.raw['benchmark_report']['criteria'] if r['id']!='SRC-01'])
    target=harness.output/'sourcing_session'
    result=evaluate(harness.source,harness.raw,target,spec,limits,harness.api,
        harness.keys[spec['provider']],harness.deadline,harness.integrity)
    harness.agent_calls+=result['api_attempts'];harness.tool_calls+=result['actions']
    for key in usage:usage[key]+=result.get('usage',{}).get(key,0)
    harness.sourcing_session_result=dict(result_file=str(target/'result.json'),result_sha256=sha(target/'result.json'),
        status=result['status'],api_attempts=result['api_attempts'],actions=result['actions'],
        hosted_actions=result['hosted_actions'],usage=result['usage'])
    write(harness.output/'usage.json',dict(usage=usage,agent_calls=harness.agent_calls,research_calls=harness.research_calls,
        sourcing=harness.sourcing_session_result))
    if result['status']!='COMPLETE':
        return harness.finish('Sourcing evaluator failed; source and mechanical evidence retained without a fabricated score.',
            dict(stage='focused_sourcing',**(result.get('failure') or {'reason':'Incomplete sourcing session'})))
    merged=read(target/'merged_report.json')
    if before!=[r for r in merged['benchmark_report']['criteria'] if r['id']!='SRC-01']:
        raise IntegrityFailure('INTEGRITY_HALT: sourcing changed another criterion')
    if merged.get('status') not in ('COMPLETE','EVALUATOR_ERROR'):raise RuntimeError('Unexpected merged sourcing status')
    harness.integrity();harness.raw=merged;harness.sourcing_row=result['sourcing']
    harness.record('focused_sourcing',{},dict(status='COMPLETE',session=harness.sourcing_session_result,criterion=result['sourcing']))
    return harness.finish('Sourcing resolved independently; engineering capability gaps remain visible.' if merged['status']!='COMPLETE' else 'All 17 criteria resolved using reusable engineering checks and the focused Astra sourcing session.')
