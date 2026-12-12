"""Standalone DEVELOPMENT mechanical evaluator with selective source tooling.

Runs all seventeen criteria once in an immutable execution snapshot, then only
the independently bound catalog leaf after actual retrieval/extraction. The
finite nonlinear assembly fallback is not wired or claimed. No live self-patch,
manual review files, old controller or designer model metadata is involved.
"""
import argparse,json,os,signal,subprocess,sys,time
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from supervisor.loop import canonical,digest
from supervisor.mechanical_runtime import snapshot,worker,hashes
from supervisor.mechanical_coverage import inventory
from supervisor.catalog_pipeline import requests,acquire,needs_research
from supervisor.source_retrieval import Collector
from supervisor.gateway_transport import GatewayTransport

ROOT=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--model',default='gpt-6-luna');parser.add_argument('--local-only',action='store_true')
    parser.add_argument('--no-retrieval',action='store_true');parser.add_argument('--timeout',type=float,default=1800)
    parser.add_argument('--audit-source-gaps',action='store_true',help='Explicitly research source subchecks even when a verified failure already decides sourcing')
    parser.add_argument('--frozen',action='store_true',help=argparse.SUPPRESS)
    a=parser.parse_args();task=json.loads((ROOT/('runtime_task.json' if a.frozen else 'task.json')).read_text());out=a.output.resolve();source=a.source.resolve()
    if not out.is_relative_to(Path(task['output']).resolve()) or out.is_relative_to(source):raise ValueError('Separate development output required')
    if not 0<a.timeout<=7200:raise ValueError('Bounded mechanical execution timeout required')
    remaining=min(a.timeout,datetime.fromisoformat(task['deadline']).timestamp()-time.time())
    if remaining<=0:raise TimeoutError('Original authorized deadline reached')
    if not a.frozen:
        out.mkdir(parents=True,exist_ok=False)
        config={k:task[k] for k in ('deadline','output','provider_gateways','budget_ledger','provider_caps_usd')}
        manifest=snapshot(ROOT,out/'execution_snapshot',config)
        command=[sys.executable,str(out/'execution_snapshot/run_mechanical_supervisor.py'),str(source),str(out),
                 '--frozen','--model',a.model,'--timeout',str(remaining)]
        if a.local_only:command+=['--local-only']
        if a.no_retrieval:command+=['--no-retrieval']
        if a.audit_source_gaps:command+=['--audit-source-gaps']
        env=dict(PATH='/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',PYTHONPATH='/home/qiushi/Documents/Codex/2026-11-02/alr/work/cadlibs:'+str(out/'execution_snapshot'))
        with (out/'supervisor.log').open('w') as log:
            p=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:p.wait(timeout=remaining+10)
            except BaseException:
                if p.poll() is None:os.killpg(p.pid,signal.SIGKILL)
                p.wait();raise
        if p.returncode:raise RuntimeError('Frozen supervisor failed; inspect saved supervisor.log')
        print(canonical(dict(status=json.loads((out/'result.json').read_text())['status'],output=str(out))),flush=True)
        return
    manifest=json.loads((ROOT/'snapshot.json').read_text())
    if hashes(ROOT)!=manifest['source_hashes'] or sha256((ROOT/'runtime_task.json').read_bytes()).hexdigest()!=manifest['configuration_sha256']:
        raise ValueError('Frozen supervisor/configuration binding changed')
    if ROOT!=out/'execution_snapshot':raise ValueError('Frozen invocation outside its own output')
    deadline=time.monotonic()+remaining
    result=worker(ROOT,source,out/'A000',deadline)
    sys.path.insert(0,str(ROOT/'evaluator/engine'))
    from registry import CRITERIA
    coverage=inventory(result,CRITERIA);acquisition=None;selected=[];skipped=[]
    if result.get('status')!='REJECTED_INPUT' and needs_research(result,a.audit_source_gaps) and not a.no_retrieval:
        selected,skipped=requests(source)
        if selected:
            binding=dict(input=digest(result['input_hashes']),code=manifest['sha256'],
                policy=digest(dict(scope='benchmark',source_scope='validated-source-facts-v1')),
                runtime=digest(result['legacy_binding']))
            acquisition=acquire(selected,Collector(out/'source_cache'),GatewayTransport(task),out/'catalog',a.model,binding,
                                deadline,allow_agentic=not a.local_only,research_sources=True)
            if acquisition['products']:
                result=worker(ROOT,source,out/'A001',deadline,out/'catalog',out/'A000/result.json')
                coverage=inventory(result,CRITERIA)
    if hashes(out/'execution_snapshot')!=manifest['source_hashes']:raise ValueError('Execution snapshot changed')
    report=dict(schema='development-mechanical-supervisor-v3',status='REJECTED_INPUT' if result.get('status')=='REJECTED_INPUT' else 'COMPLETE' if coverage.get('criterion_decisions_complete') else 'INCOMPLETE',
        criterion_status='COMPLETE' if coverage.get('criterion_decisions_complete') else 'INCOMPLETE',
        exhaustive_subcheck_status='COMPLETE' if coverage.get('exhaustive_subchecks_complete') else 'INCOMPLETE',
        scope='All seventeen benchmark criterion decisions; exhaustive subchecks and release acceptance reported separately',coverage=coverage,
        worker_result=str(out/('A001' if (out/'A001/result.json').exists() else 'A000')/'result.json'),
        snapshot=manifest,source_acquisition=acquisition,source_skips=skipped,
        paid_calls=acquisition['agent_calls'] if acquisition else 0,
        benchmark_strength=next((r.get('strength_report') for r in result.get('benchmark_report',{}).get('criteria',[]) if r['id']=='HC-05'),None),
        known_unimplemented=['Calibrated physical strength/nonlinear contact (not required by nominal-linear-stress-v1)',
                             'Complete retention/bridge evidence acquisition for otherwise undecided cases'],
        published_release=False,independent_final_acceptance=False)
    (out/'result.json').write_text(canonical(report)+'\n')
    print(canonical(dict(status=report['status'],resolved_criteria=len(coverage['resolved_criteria']),
        unresolved_criteria=coverage['unresolved_criteria'],paid_calls=report['paid_calls'],published_release=False)),flush=True)


if __name__=='__main__':main()
