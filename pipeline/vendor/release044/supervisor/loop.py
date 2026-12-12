"""Bounded evidence acquisition; only the programmatic evaluator decides results.

Tools and candidate arguments are supplied by trusted adapters. A planner can
choose a candidate, never create a score, change the submission, or execute code.
The journal suppresses duplicate actions/calls even across process restarts.
"""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True)
class Candidate:
    tool: str
    version: str
    arguments: dict
    affected_jobs: tuple
    automatic: bool = False
    priority: int = 0

    @property
    def key(self):
        return digest(self.__dict__)


@dataclass(frozen=True)
class Gap:
    kind: str
    subject: str
    evidence: dict
    candidates: tuple = ()

    @property
    def key(self):
        # No designer/model identity or arbitrary row order in this key.
        return digest(dict(kind=self.kind, subject=self.subject, evidence=self.evidence))


@dataclass(frozen=True)
class Tool:
    version: str
    gap_kinds: frozenset
    execute: object
    validate: object
    agentic: bool = False


class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS events (key TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL)')

    def claim(self, key, kind, payload):
        """Persist before any external action; a crash cannot trigger a repeat."""
        with sqlite3.connect(self.path, timeout=30) as db:
            cur = db.execute('INSERT OR IGNORE INTO events VALUES (?,?,?,?)',
                             (key, kind, 'IN_FLIGHT', canonical(payload)))
            return cur.rowcount == 1

    def finish(self, key, status, payload):
        with sqlite3.connect(self.path, timeout=30) as db:
            row = db.execute('SELECT status FROM events WHERE key=?', (key,)).fetchone()
            if not row or row[0] != 'IN_FLIGHT':
                raise ValueError('Event must be claimed exactly once before completion')
            db.execute('UPDATE events SET status=?,payload=? WHERE key=?',
                       (status, canonical(payload), key))

    def get(self, key):
        with sqlite3.connect(self.path) as db:
            row = db.execute('SELECT kind,status,payload FROM events WHERE key=?', (key,)).fetchone()
        return None if row is None else dict(kind=row[0], status=row[1], payload=json.loads(row[2]))

    def claim_slot(self, prefix, count, kind, payload):
        for n in range(count):
            key = digest([prefix, n])
            if self.claim(key, kind, payload):
                return key
        return None


def completion(report, expected_criteria):
    rows = report.get('criteria', [])
    ids = [r.get('id') for r in rows]
    if len(ids) != len(set(ids)) or set(ids) != set(expected_criteria):
        raise ValueError('Missing, duplicate or unrecognized criteria')
    resolved = [r['id'] for r in rows if r.get('status') == 'DECIDED'
                and r.get('verdict') in ('YES', 'NO')
                and r.get('basis') == 'VERIFIED_EVIDENCE']
    # A decided conjunction can contain unknown subchecks. Preserve this as a
    # separate, required acceptance dimension instead of hiding them under NO.
    unknown = report.get('unresolved_subchecks')
    if not isinstance(unknown, list):
        raise ValueError('Explicit subcheck coverage inventory required')
    complete = len(resolved) == len(ids) and not unknown
    return dict(acceptance_complete=complete, resolved_criteria=sorted(resolved),
                unresolved_criteria=sorted(set(ids)-set(resolved)),
                unresolved_subchecks=deepcopy(unknown))


class Supervisor:
    def __init__(self, tools, planner, journal, expected_criteria,
                 max_actions=32, max_agent_calls=8, max_calls_per_gap=2):
        self.tools = dict(tools)
        self.planner = planner
        self.journal = journal
        self.expected = tuple(expected_criteria)
        self.max_actions = max_actions
        self.max_agent_calls = max_agent_calls
        self.max_calls_per_gap = max_calls_per_gap

    def _candidates(self, gap):
        result = {}
        for c in gap.candidates:
            tool = self.tools.get(c.tool)
            if tool is None or c.version != tool.version or gap.kind not in tool.gap_kinds:
                continue
            if not c.affected_jobs or len(c.affected_jobs) != len(set(c.affected_jobs)):
                raise ValueError('Adapter must declare affected jobs exactly once')
            result[c.key] = c
        return result

    def run(self, binding, evaluate, deadline):
        """evaluate(validated_evidence, affected_jobs) -> (report, gaps).

        binding contains submission, evaluator, policy and tool-runtime hashes.
        The callback reruns actual affected checks, not model-written verdicts.
        """
        if set(binding) != {'input', 'code', 'policy', 'runtime'} or not all(
                isinstance(v, str) and len(v) == 64 and all(c in '0123456789abcdef' for c in v)
                for v in binding.values()):
            raise ValueError('Exact input/code/policy/runtime binding required')
        trusted_binding = deepcopy(binding)
        scope = digest(trusted_binding)
        evidence = {}
        affected = None
        agent_calls = actions = cache_hits = 0
        reasons = []
        while True:
            if time.monotonic() >= deadline:
                reasons.append('DEADLINE')
                break
            report, gaps = evaluate(deepcopy(evidence), affected)
            coverage = completion(report, self.expected)
            if coverage['acceptance_complete']:
                return dict(status='COMPLETE', report=report, coverage=coverage,
                            agent_calls=agent_calls, tool_actions=actions, cache_hits=cache_hits)
            if not all(isinstance(g, Gap) for g in gaps):
                raise ValueError('Trusted adapter must emit typed gaps')
            progressed = False
            # All deterministic candidates across ALL gaps run before any model
            # call. Duplicate gap emission and input ordering cannot cause calls.
            unique = {g.key: g for g in gaps}
            ordered = sorted(unique.values(), key=lambda g: g.key)
            for automatic in (True, False):
                for gap in ordered:
                    candidates = self._candidates(gap)
                    available = {}
                    for key, c in candidates.items():
                        action_key = digest([scope, gap.key, key])
                        saved = self.journal.get(action_key)
                        if saved and saved['status'] == 'VALIDATED' and action_key not in evidence:
                            # Cached payload is independently revalidated under
                            # the same full binding before it reaches evaluator.
                            tool = self.tools[c.tool]
                            value = tool.validate(deepcopy(gap), deepcopy(c.arguments),
                                                  deepcopy(saved['payload']['raw']))
                            if canonical(value) != canonical(saved['payload']['validated']):
                                raise ValueError('Cached evidence no longer validates identically')
                            evidence[action_key] = value
                            affected = c.affected_jobs
                            cache_hits += 1
                            progressed = True
                            break
                        # An automatic agentic tool needs no second model to
                        # choose it, but still runs after ALL deterministic work.
                        programmatic = c.automatic and not self.tools[c.tool].agentic
                        if not saved and programmatic == automatic:
                            available[key] = c
                    if progressed:
                        break
                    if not available:
                        continue
                    if actions >= self.max_actions:
                        reasons.append('ACTION_LIMIT')
                        continue
                    auto_candidates={k:c for k,c in available.items() if c.automatic}
                    if automatic or auto_candidates:
                        choices=auto_candidates or available
                        selected=min(choices,key=lambda k:(choices[k].priority,k))
                    else:
                        if self.planner is None or agent_calls >= self.max_agent_calls:
                            reasons.append('AGENT_LIMIT_OR_DISABLED')
                            continue
                        # Each unchanged evidence/candidate set gets at most one
                        # call. Different models do not bypass this journal key.
                        call_key = digest([scope, gap.key, 'planner', sorted(available)])
                        gap_calls = [digest([[scope, gap.key, 'call_slot'], n])
                                     for n in range(self.max_calls_per_gap)]
                        slot = next((k for k in gap_calls if self.journal.get(k) is None), None)
                        if slot is None or self.journal.get(call_key) is not None:
                            reasons.append('UNCHANGED_GAP_ALREADY_ATTEMPTED')
                            continue
                        problem = dict(binding=trusted_binding, gap_kind=gap.kind,
                            subject=gap.subject, evidence=deepcopy(gap.evidence),
                            candidates={k: deepcopy(c.__dict__) for k, c in available.items()})
                        if not self.journal.claim(call_key, 'planner', dict(problem_sha256=digest(problem))):
                            continue
                        if not self.journal.claim(slot, 'gap_call_slot', dict(call_key=call_key)):
                            self.journal.finish(call_key, 'NOT_DISPATCHED', {})
                            continue
                        run_slot = self.journal.claim_slot([scope, 'total_agent_calls'], self.max_agent_calls,
                                                           'run_call_slot', dict(call_key=call_key))
                        if run_slot is None:
                            self.journal.finish(call_key, 'NOT_DISPATCHED', {})
                            self.journal.finish(slot, 'NOT_DISPATCHED', {})
                            reasons.append('PERSISTENT_AGENT_LIMIT')
                            continue
                        agent_calls += 1
                        try:
                            proposal = self.planner(deepcopy(problem), call_key, deadline)
                            if not isinstance(proposal, dict) or set(proposal) != {'candidate_id'}:
                                raise ValueError('Planner may only select a supplied tool candidate')
                            selected = proposal['candidate_id']
                            if selected not in available:
                                raise ValueError('Unapproved candidate')
                            self.journal.finish(call_key, 'SELECTED', proposal)
                            self.journal.finish(slot, 'USED', dict(call_key=call_key))
                        except Exception as exc:
                            self.journal.finish(call_key, 'REJECTED', dict(error_type=type(exc).__name__))
                            self.journal.finish(slot, 'USED', dict(call_key=call_key))
                            reasons.append('PLANNER_REJECTED')
                            continue
                    c = available[selected]
                    action_key = digest([scope, gap.key, selected])
                    if not self.journal.claim(action_key, 'tool', dict(tool=c.tool, arguments=c.arguments)):
                        continue
                    action_slot = self.journal.claim_slot([scope, 'total_actions'], self.max_actions,
                                                          'run_action_slot', dict(action_key=action_key))
                    if action_slot is None:
                        self.journal.finish(action_key, 'NOT_DISPATCHED', {})
                        reasons.append('PERSISTENT_ACTION_LIMIT')
                        continue
                    actions += 1
                    tool = self.tools[c.tool]
                    if tool.agentic:
                        if agent_calls >= self.max_agent_calls:
                            self.journal.finish(action_key, 'NOT_DISPATCHED', {})
                            reasons.append('AGENT_LIMIT')
                            continue
                        slot = self.journal.claim_slot([scope,gap.key,'call_slot'],self.max_calls_per_gap,
                                                       'gap_call_slot',dict(action_key=action_key))
                        run_slot = self.journal.claim_slot([scope,'total_agent_calls'],self.max_agent_calls,
                                                           'run_call_slot',dict(action_key=action_key)) if slot else None
                        if run_slot is None:
                            self.journal.finish(action_key, 'NOT_DISPATCHED', {})
                            if slot:self.journal.finish(slot, 'NOT_DISPATCHED', {})
                            reasons.append('PERSISTENT_AGENT_LIMIT')
                            continue
                        agent_calls += 1
                    try:
                        raw = tool.execute(deepcopy(gap), deepcopy(c.arguments), deadline)
                        value = tool.validate(deepcopy(gap), deepcopy(c.arguments), deepcopy(raw))
                        canonical(value)
                        self.journal.finish(action_key, 'VALIDATED', dict(raw=raw, validated=value))
                        evidence[action_key] = deepcopy(value)
                        affected = c.affected_jobs
                        progressed = True
                        break
                    except Exception as exc:
                        self.journal.finish(action_key, 'REJECTED', dict(error_type=type(exc).__name__))
                        reasons.append('TOOL_OR_VALIDATION_FAILED')
                if progressed:
                    break
            if not progressed:
                reasons.append('NO_VALIDATED_ACTION_REMAINS')
                break
        # No model-policy shortcut is able to reach COMPLETE.
        if 'report' not in locals():
            report, _ = evaluate({}, ())
            coverage = completion(report, self.expected)
        return dict(status='INCOMPLETE', report=report, coverage=coverage,
                    reasons=sorted(set(reasons)), agent_calls=agent_calls,
                    tool_actions=actions, cache_hits=cache_hits)
