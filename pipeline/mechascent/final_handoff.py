"""Hash-bound recovery of an already finished, unaccepted final hand-in.

Never repeats the designer, changes a design, carries an invented score, or
extends the original per-design budget. The new evaluator admits the saved
terminal bytes itself. Initial scope: D0-only stopped runs with no evaluations.
"""
import copy
import json
from pathlib import Path
from .config import read
from .files import tree,sha,digest

SCHEMA='authorized-terminal-final-handoff-v1'

def comparable(config):
    value=copy.deepcopy(config);value.pop('release_sha256',None)
    return value

def bind_terminal(previous_run, config):
    root=Path(previous_run).resolve();state=read(root/'status.json');old=read(root/'experiment.json')
    if comparable(old)!=comparable(config):
        raise ValueError('Terminal continuation cannot change model, effort, rules or budgets')
    if (state.get('status')!='STOPPED_DESIGNER_BUDGET_EXCEEDED' or state.get('records')
            or state.get('current_stage')!='D0' or set(state.get('stages',{}))!={'D0'}):
        raise ValueError('Only a terminal D0 hand-in without evaluated records is eligible')
    stage=state['stages']['D0']
    if stage.get('status')!='BUDGET_EXCEEDED' or stage.get('model')!=old['designer']['model'] or stage.get('reasoning')!=old['designer']['reasoning']:
        raise ValueError('Terminal designer identity/status mismatch')
    number=stage.get('calls')
    if type(number) is not int or number<1:raise ValueError('No completed final response')
    folder=root/'private/D0';response=folder/('response-'+str(number).zfill(4)+'.json')
    raw=read(response)
    if raw.get('calls') or raw.get('stop') not in ('end_turn','completed','stop_sequence'):
        raise ValueError('The last completed response was not a final answer')
    if raw.get('metadata',{}).get('model')!=old['designer']['model']:
        raise ValueError('Final response model identity mismatch')
    events=root/'events.jsonl';records=[json.loads(x) for x in events.read_text().splitlines()]
    final_feedback=[x for x in records if x.get('kind')=='format_feedback' and x.get('stage')=='D0']
    if not final_feedback or not final_feedback[-1].get('message'):
        raise ValueError('No deterministic final-format rejection evidence')
    source=folder/'workspace/submission'
    if not source.is_dir() or source.is_symlink():raise ValueError('Missing original terminal artifact')
    files=tree(source)
    paths=[root/'status.json',root/'experiment.json',root/'freeze.json',response,events]
    paths.extend(sorted(folder.glob('tool-*.json')))
    return dict(schema=SCHEMA,start_index=0,source=str(source),files=files,previous_run=str(root),
        previous_release=read(root/'freeze.json')['release'],previous_designer_stage=stage,
        previous_config_sha256=digest(old),continuation_config_sha256=digest(config),
        evidence={str(p):sha(p) for p in paths},last_final_response=str(response),
        final_rejection_feedback=final_feedback[-1],
        intervention='Authorized new controller after terminal final-hand-in loop; unchanged terminal files re-evaluated, no repeated D0 designer and no retroactive historical score')

def verify_terminal(seed):
    if seed.get('schema')!=SCHEMA or seed.get('start_index')!=0:
        raise ValueError('Invalid terminal hand-in schema/index')
    root=Path(seed['previous_run']).resolve();source=Path(seed['source']).resolve()
    if source!=root/'private/D0/workspace/submission':raise ValueError('Unexpected terminal artifact location')
    if tree(source)!=seed['files']:raise ValueError('Terminal submission changed')
    if any(not Path(p).resolve().is_relative_to(root) or sha(p)!=h for p,h in seed['evidence'].items()):
        raise ValueError('Terminal source evidence changed')
    old=read(root/'experiment.json')
    if digest(old)!=seed['previous_config_sha256']:raise ValueError('Old configuration changed')
    return source

def bind_sequence(previous_sequence,spec):
    root=Path(previous_sequence).resolve();state=read(root/'status.json');plan=read(root/'plan.json')
    if state.get('status')!='FINISHED_WITH_STOPPED_RUNS':raise ValueError('Previous sequence is not terminal')
    old_entries=plan['sequence']['experiments'];new_entries=spec['experiments']
    if [e['id'] for e in old_entries]!=[e['id'] for e in new_entries]:raise ValueError('Run identities/order changed')
    seeds={}
    for old,new in zip(old_entries,new_entries):
        if comparable(old['config'])!=comparable(new['config']):raise ValueError('Sequence configuration changed')
        seeds[new['id']]=bind_terminal(root/'runs'/new['id'],new['config'])
    return dict(schema='terminal-hand-in-sequence-v1',previous_sequence=str(root),seeds=seeds,
        evidence={str(p):sha(p) for p in [root/'status.json',root/'plan.json']})

def verify_sequence(binding,spec):
    if binding.get('schema')!='terminal-hand-in-sequence-v1':raise ValueError('Unknown terminal sequence binding')
    if any(sha(p)!=h for p,h in binding['evidence'].items()):raise ValueError('Previous sequence changed')
    for entry in spec['experiments']:
        seed=binding['seeds'][entry['id']];verify_terminal(seed)
        if seed!=bind_terminal(seed['previous_run'],entry['config']):raise ValueError('Terminal hand-in cannot be replayed')
