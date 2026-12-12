"""Preserve bounded assembly evidence when its unchanged wall limit expires.

Only TimeoutExpired is converted into explicit missing coverage. Crashes, invalid
JSON and unrelated failures still reject the evaluation. No geometric verdict is
inferred from elapsed time. Checkpoints are private to this fresh invocation.
"""
import subprocess
import time
from common import ROOT, command, finding, read, sha, write

LIMIT_SECONDS = 1000


def checkpoint(run, sequence, motions=None, tools=None, lifecycle=None,
               phase=None, operation=None):
    write(run/'assembly_checkpoint.json', dict(
        sequence={k:v for k,v in sequence.items() if k!='steps'},
        operations=list(motions or []), tool_checks=list(tools or []),
        lifecycle=lifecycle, phase=phase, operation=operation))


def partial_result(saved, elapsed):
    rule=read(ROOT/'rules/nominal_assembly_v2_draft.json')
    phase=saved.get('phase') or 'assembly initialization'
    operation=saved.get('operation')
    reason=(f'Assembly evaluator reached its {LIMIT_SECONDS}-second limit during '
            f'{phase}'+(f' at operation {operation}' if operation else '')+
            '; remaining geometry is not certified')
    def pending():
        return dict(**finding(False,reason),evaluation_state='NOT_RUN',
                    coverage_limit='assembly_wall_timeout',operation=operation)
    def aggregate(rows):
        return dict(**finding(False,reason,any(r.get('finding_code')=='demonstrated_failure' for r in rows)),
                    checks=[*rows,pending()])
    motions=saved.get('operations',[]);tools=saved.get('tool_checks',[])
    tests={'A1':saved.get('sequence') or pending(),
           'A2':aggregate(motions),'A3':aggregate(tools),'A4':pending(),
           'A5':dict(saved.get('lifecycle') or pending(),
                     ideal_holding_assumption=rule['version'],
                     physical_holding_capacity_certified=False)}
    return dict(**finding(False,reason,any(r.get('finding_code')=='demonstrated_failure' for r in tests.values())),
                checks=tests,operations=motions,tool_checks=tools,method=rule['version'],
                model_assumptions=rule,rule_sha256=sha(ROOT/'rules/nominal_assembly_v2_draft.json'),
                coverage_limit='assembly_wall_timeout',limit_seconds=LIMIT_SECONDS,
                elapsed_seconds=elapsed,interrupted_phase=phase,interrupted_operation=operation,
                diagnostic_coverage=20*sum(r['status']=='PASS' for r in tests.values()),
                physical_assembly_certified=False,full_diagnostic_coverage=False)


def execute(source, run):
    # Never recover stale output from another attempt or a previous invocation.
    for filename in ['assembly_checkpoint.json','assembly_result.json']:
        (run/filename).unlink(missing_ok=True)
    start=time.monotonic()
    try:
        return command([ROOT/'assembly_nominal.py',source,run],
                       run/'assembly.log',timeout=LIMIT_SECONDS,cad=True)
    except subprocess.TimeoutExpired:
        elapsed=time.monotonic()-start
        path=run/'assembly_checkpoint.json'
        saved=read(path) if path.exists() else {}
        write(run/'assembly_result.json',partial_result(saved,elapsed))
        record=dict(status='COVERAGE_LIMIT',limit_seconds=LIMIT_SECONDS,
                    elapsed_seconds=elapsed,checkpoint_present=path.exists(),
                    interrupted_operation=saved.get('operation'),
                    reason='CAD child terminated by existing stage wall limit; partial evidence retained')
        write(run/'assembly_timeout.json',record)
        return record
