"""Prospectively frozen, sequential experiments; no resume or human repair API."""
import copy
import re
from pathlib import Path
from .config import ROOT, read, validate
from .files import digest, write
from .release import imports, verify
from .experiment import Experiment, controller_hashes
from .agent.common import now
from . import runtime


def validate_sequence(value):
    value = copy.deepcopy(value)
    required = dict(schema='mechascent-sequence-v1', intervention='none',
                    fresh_start_per_experiment=True, continue_after_designer_stop=True,
                    stop_on_evaluator_or_integrity_error=True)
    if set(value) != set(required) | {'experiments'}:
        raise ValueError('Unknown or missing sequence setting')
    if any(type(value[k]) is not type(v) or value[k] != v for k, v in required.items()):
        raise ValueError('Unsupported sequence protocol')
    entries = value['experiments']
    if not isinstance(entries, list) or not 2 <= len(entries) <= 8:
        raise ValueError('A sequence needs two to eight independent experiments')
    names = set(); common = None
    for entry in entries:
        if set(entry) != {'id', 'config'} or not isinstance(entry['id'], str):
            raise ValueError('Each sequence entry needs id and complete config')
        if not re.fullmatch('[a-z][a-z0-9_]{0,63}', entry['id']) or entry['id'] in names:
            raise ValueError('Invalid or repeated experiment id')
        names.add(entry['id'])
        entry['config'] = validate(entry['config'])
        if entry['config'].get('evaluation_mode')!='typed_programmatic':raise ValueError('Sequences in129 require typed_programmatic configurations')
        comparable = copy.deepcopy(entry['config'])
        comparable.pop('name', None)
        for field in ('model', 'provider', 'reasoning'):
            comparable['designer'].pop(field)
        if common is None:
            common = comparable
        elif comparable != common:
            raise ValueError('Comparison must share evaluator, rules, iteration count and resource limits')
    return value


def prepare(manifest, runtime_path, output, ledger, previous_sequence=None, terminal_handoffs=None):
    spec = validate_sequence(read(manifest))
    # All read-only preflight work precedes creating the prospective plan.
    checked = runtime.doctor(runtime_path)
    imports()
    from .budget import BudgetLedger
    ledger = Path(ledger).resolve()
    if not ledger.is_file():
        raise ValueError('Sequence requires the existing aggregate budget ledger')
    budget = BudgetLedger(ledger, spec['experiments'][0]['config']['provider_caps_usd']).snapshot()
    if budget['accounting_fault']:
        raise RuntimeError('Aggregate budget accounting fault')
    output = Path(output).resolve()
    if output == ROOT or output.is_relative_to(ROOT/'vendor'):
        raise ValueError('Sequence output cannot replace package or frozen evaluator')
    plan = dict(schema='mechascent-sequence-plan-v1', created_at=now(), sequence=spec,
                release=checked['release'], controller=controller_hashes(),
                runtime=checked['runtime'], runtime_pins=read(ROOT/'runtime.lock.json'),
                ledger=str(ledger), output=str(output), initial_budget=budget)
    if previous_sequence is not None and terminal_handoffs is not None:
        raise ValueError('Choose exactly one continuation protocol')
    if terminal_handoffs is not None:
        from .final_handoff import bind_sequence
        plan['terminal_handoffs']=bind_sequence(terminal_handoffs,spec)
    if previous_sequence is not None:
        from .continuation import bind
        plan['continuation']=bind(previous_sequence,spec['experiments'][0])
    output.mkdir(parents=True, exist_ok=False)
    write(output/'plan.json', plan)
    (output/'plan.json').chmod(0o444)
    write(output/'status.json', dict(status='PREPARED_NOT_STARTED', plan_sha256=digest(plan), records=[]))
    return dict(status='PREPARED_NOT_STARTED', plan_sha256=digest(plan), output=str(output),
                experiments=[dict(id=e['id'], designs=e['config']['revisions']+1,
                             designer=e['config']['designer'], evaluator=e['config']['evaluator'])
                             for e in spec['experiments']], budget=budget)


class Sequence:
    def __init__(self, output, expected_sha256):
        self.root = Path(output).resolve()
        self.plan = read(self.root/'plan.json')
        if digest(self.plan) != expected_sha256 or self.plan['output'] != str(self.root):
            raise ValueError('Prepared plan identity mismatch')
        self.expected = expected_sha256
        self.spec = validate_sequence(self.plan['sequence'])
        self.state = read(self.root/'status.json')
        if self.state['status'] != 'PREPARED_NOT_STARTED' or self.state['plan_sha256'] != expected_sha256:
            raise RuntimeError('Sequence already started; resume and retries are disabled')
        self.check_frozen()

    def check_frozen(self):
        if digest(read(self.root/'plan.json')) != self.expected:
            raise RuntimeError('Prepared sequence changed')
        if verify() != self.plan['release'] or controller_hashes() != self.plan['controller']:
            raise RuntimeError('Prepared evaluator/controller changed; no hot fixes')
        if 'terminal_handoffs' in self.plan:
            from .final_handoff import verify_sequence
            verify_sequence(self.plan['terminal_handoffs'],self.spec)
        if 'continuation' in self.plan:
            from .continuation import verify_seed
            verify_seed(self.plan['continuation'])
        if read(ROOT/'runtime.lock.json') != self.plan['runtime_pins']:
            raise RuntimeError('Prepared runtime pins changed')
        from .files import sha
        for kind, files in self.plan['runtime_pins']['files'].items():
            for name, expected in files.items():
                if sha(Path(self.plan['runtime'][kind])/name) != expected:
                    raise RuntimeError('Prepared runtime artifact changed')

    def save(self):
        write(self.root/'status.json', self.state)

    def run(self, keys):
        required = {entry['config'][role]['provider'] for entry in self.spec['experiments']
                    for role in ('designer', 'evaluator')}
        if any(not isinstance(keys.get(p), str) or not keys[p] for p in required):
            raise ValueError('Configured provider credentials unavailable')
        # Exclusive persistent claim; interrupted attempts cannot be replayed.
        with (self.root/'execution.lock').open('x') as f:
            f.write(now()+'\n')
        self.state.update(status='RUNNING', started_at=now())
        self.save()
        try:
            for entry in self.spec['experiments']:
                self.check_frozen()
                self.state['current_experiment'] = entry['id']; self.save()
                run_root = self.root/'runs'/entry['id']
                exp = Experiment(copy.deepcopy(entry['config']), self.plan['runtime'], run_root,
                                 Path(self.plan['ledger']), keys)
                try:
                    if 'terminal_handoffs' in self.plan:
                        exp.run(seed=self.plan['terminal_handoffs']['seeds'][entry['id']])
                    elif entry is self.spec['experiments'][0] and 'continuation' in self.plan:
                        exp.run(seed=self.plan['continuation'])
                    else:
                        exp.run()
                finally:
                    self.state['records'].append(dict(id=entry['id'], status=exp.state['status'],
                        evaluated_designs=len(exp.state['records']), best_design=exp.state['best_design'],
                        status_path=str(run_root/'status.json')))
                    self.save()
                self.check_frozen()
                status = exp.state['status']
                if status not in ('COMPLETE', 'STOPPED_DESIGNER_BUDGET_EXCEEDED'):
                    self.state['status'] = 'STOPPED_EVALUATOR_OR_INFRASTRUCTURE'
                    return self.state
            self.state['status'] = ('COMPLETE' if all(r['status']=='COMPLETE' for r in self.state['records'])
                                    else 'FINISHED_WITH_STOPPED_RUNS')
            return self.state
        except BaseException as exc:
            # Exception text may contain provider or tool input; exact per-run
            # evidence is recorded by Experiment with its own secret redaction.
            self.state.update(status='ERROR', error_type=type(exc).__name__)
            raise
        finally:
            self.state.update(finished_at=now(), current_experiment=None)
            imports()
            from .budget import BudgetLedger
            self.state['budget'] = BudgetLedger(self.plan['ledger'],
                self.spec['experiments'][0]['config']['provider_caps_usd']).snapshot()
            self.save()
