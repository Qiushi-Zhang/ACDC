import argparse
import getpass
import json
import subprocess
import sys
import threading
from pathlib import Path
from .config import ROOT, load, select, models
from .files import write
from .release import verify
from . import runtime

def parser():
    p=argparse.ArgumentParser(description='Frozen MechAscent experiments')
    sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('verify'); sub.add_parser('models')
    q=sub.add_parser('configure'); q.add_argument('--base',type=Path,default=ROOT/'config/typed-astra-low-129.json')
    q.add_argument('--output',type=Path,required=True); q.add_argument('--revisions',type=int)
    q.add_argument('--evaluation-mode', choices=('typed_programmatic',))
    for role in ('designer','evaluator'):
        q.add_argument('--'+role+'-model'); q.add_argument('--'+role+'-effort')
    q=sub.add_parser('doctor'); q.add_argument('--runtime',type=Path,required=True)
    q=sub.add_parser('sequence-plan'); q.add_argument('--manifest',type=Path,required=True)
    q.add_argument('--previous-sequence',type=Path,help='Explicit authorized re-evaluation of preserved failed D0')
    q.add_argument('--terminal-handoffs',type=Path,help='Versioned continuation of terminal final-hand-in failures; no repeated designers')
    q.add_argument('--runtime',type=Path,required=True); q.add_argument('--output',type=Path,required=True)
    q.add_argument('--ledger',type=Path,required=True)
    q=sub.add_parser('sequence-run'); q.add_argument('--output',type=Path,required=True)
    q.add_argument('--plan-sha256',required=True)
    for name in ('plan','run','evaluate'):
        q=sub.add_parser(name); q.add_argument('--config',type=Path,required=True)
        q.add_argument('--runtime',type=Path,required=True)
        q.add_argument('--output',type=Path,required=True)
        q.add_argument('--ledger',type=Path,required=True)
        q.add_argument('--inside',action='store_true',help=argparse.SUPPRESS)
        if name in ('plan','run'):
            q.add_argument('--previous-run',type=Path,help='Authorized corrected continuation from terminal unscored design')
            q.add_argument('--regrade-all-submitted',action='store_true',help='Re-evaluate every saved submitted design under this corrected evaluator, then generate only remaining revisions')
            q.add_argument('--allow-evaluator-call-limit-increase',action='store_true',help='Explicitly authorize only a larger evaluator agent-call cap on continuation')
        if name=='evaluate':
            q.add_argument('source',type=Path); q.add_argument('--local-only',action='store_true')
    return p

def main(argv=None):
    a=parser().parse_args(argv)
    if a.action=='verify':
        print(json.dumps(verify(),indent=2));return
    if a.action=='models':
        print(json.dumps({k:dict(provider=v['provider'],efforts=v['efforts']) for k,v in models().items()},indent=2));return
    if a.action=='configure':
        c=load(a.base)
        for role in ('designer','evaluator'):
            c=select(c,role,getattr(a,role+'_model'),getattr(a,role+'_effort'))
        if a.revisions is not None:
            c['revisions']=a.revisions
        if a.evaluation_mode:
            c['evaluation_mode']=a.evaluation_mode
            if a.evaluation_mode=='agent_led':
                c.setdefault('agent_harness',dict(max_agent_calls=32,max_tool_calls=128,max_preparations=3,max_research_calls=8))
        from .config import validate
        if a.output.exists():raise ValueError('Configuration exists; choose a new filename')
        write(a.output,validate(c));print(str(a.output.resolve()));return
    if a.action=='doctor':
        print(json.dumps(runtime.doctor(a.runtime),indent=2));return
    if a.action=='sequence-plan':
        from .sequence import prepare
        print(json.dumps(prepare(a.manifest,a.runtime,a.output,a.ledger,a.previous_sequence,a.terminal_handoffs),indent=2));return
    if a.action=='sequence-run':
        from .sequence import Sequence
        sequence=Sequence(a.output,a.plan_sha256)
        if not sys.stdin.isatty():
            raise RuntimeError('Interactive memory-only credential input required; no environment or disk credential lookup')
        keys={}
        try:
            providers={entry['config'][role]['provider'] for entry in sequence.spec['experiments']
                       for role in ('designer','evaluator')}
            for provider in sorted(providers):
                keys[provider]=getpass.getpass(provider+' API key (memory only): ')
                if not keys[provider]:raise ValueError('Missing '+provider+' credential')
            print(json.dumps(sequence.run(keys),indent=2))
        finally:
            keys.clear()
        return
    c=load(a.config)
    if c.get('evaluation_mode')!='typed_programmatic':raise ValueError('Use a typed_programmatic129 config; legacy mechanical agent modes cannot launch')
    r=runtime.load(a.runtime); release=verify()
    seed=None
    if getattr(a,'previous_run',None):
        from .continuation import bind_experiment
        seed=bind_experiment(a.previous_run,c,allow_evaluator_call_limit_increase=a.allow_evaluator_call_limit_increase,regrade_all_submitted=a.regrade_all_submitted)
    if a.output.exists():raise ValueError('Existing run/output is immutable; choose a new path')
    if a.output.resolve().is_relative_to(ROOT/'vendor'):
        raise ValueError('Output cannot be inside frozen source')
    from .release import imports
    imports()
    from .budget import BudgetLedger
    if a.action=='plan':
        # Read the aggregate ledger only; plan never creates or resets a budget.
        budget=None
        if a.ledger.exists():
            budget=BudgetLedger(a.ledger,c['provider_caps_usd']).snapshot()
        print(json.dumps(dict(status='PREPARED_NOT_STARTED',designs=c['revisions']+1,
            labels=['D'+str(i) for i in range(c['revisions']+1)],designer=c['designer'],
            evaluator=c['evaluator'],release=release,output=str(a.output.resolve()),budget=budget,continuation=seed),indent=2));return
    runtime.doctor(a.runtime)
    keys={}
    try:
        roles=(c['designer'],c['evaluator']) if a.action=='run' else (c['evaluator'],)
        if not getattr(a,'local_only',False):
            if not sys.stdin.isatty():
                raise RuntimeError('Interactive memory-only credential input required; no environment or disk credential lookup')
            for provider in sorted({role['provider'] for role in roles}):
                keys[provider]=getpass.getpass(provider+' API key (memory only): ')
                if not keys[provider]:raise ValueError('Missing '+provider+' credential')
        if a.action=='run':
            from .experiment import Experiment
            e=Experiment(c,r,a.output,a.ledger,keys);e.run(seed)
            print(json.dumps(e.state,indent=2))
        else:
            from .evaluate import evaluate_via_runtime
            report=evaluate_via_runtime(a.source,a.output,c,r,a.ledger,keys,local_only=a.local_only)
            print(json.dumps({k:report[k] for k in ('status','score','elapsed_seconds','paid_calls')},indent=2))
    finally:
        keys.clear()

if __name__=='__main__':main()
