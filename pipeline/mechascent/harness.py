"""Agent-led evaluation using original, reusable engineering tools.

No experiment is launched on import. Tool and provider calls remain bounded and
all terminal paths produce a report, including early capability failures.
"""
from .attempt_outcomes import IntegrityFailure
import copy
import json
import threading
import time
from pathlib import Path

from .config import ROOT, read
from .files import tree, digest, write
from .release import verify, imports, SOURCE
from .harness_protocol import SYSTEM, TOOLS, VERSION, validate_call


def controller_binding():
    return {k:v for k,v in tree(ROOT/'mechascent').items() if '__pycache__' not in Path(k).parts and not k.endswith('.pyc')}


def pointer(value, path):
    if path:
        for token in path.split('/')[1:]:
            token = token.replace('~1', '/').replace('~0', '~')
            if isinstance(value, list):
                if not token.isdigit() or (len(token) > 1 and token[0] == '0'): raise ValueError('Invalid array pointer')
                value = value[int(token)]
            else: value = value[token]
    return value


def readable(root, files, args):
    name = args['file']
    if name not in files or not name.endswith(('.json', '.txt', '.md', '.csv')):
        raise ValueError('Choose a listed text artifact; binary geometry uses CAD tools')
    path = Path(root)/name
    if name.endswith('.json'):
        value = pointer(read(path), args.get('pointer', ''))
    else:
        if args.get('pointer'): raise ValueError('JSON pointer is only for JSON')
        lines = path.read_text().splitlines(); start = args['start_line']-1
        value = dict(lines=lines[start:start+args['line_count']], start_line=start+1, total_lines=len(lines))
    if len(json.dumps(value, allow_nan=False)) > 24000: raise ValueError('Narrow the pointer or requested lines')
    return dict(file=name, file_sha256=files[name], value=value)


def report_from_raw(raw, criteria):
    """Early outcomes are reports, not an exception from an empty 17-row table."""
    existing = raw.get('benchmark_report', {}).get('criteria', [])
    if existing and ({r.get('id') for r in existing} != set(criteria) or len(existing) != len(criteria)):
        raise ValueError('Malformed engine criterion population')
    rows = copy.deepcopy(existing) if existing else [dict(id=k, status='NOT_EVALUATED', verdict=None, points=None,
        evidence=dict(reason=raw.get('status', 'NOT_STARTED'), measured=False)) for k in criteria]
    benchmark = raw.get('benchmark_report', {})
    complete = raw.get('status') == 'COMPLETE' and benchmark.get('status') == 'COMPLETE'
    if complete and not all(r.get('status') == 'DECIDED' for r in rows): raise ValueError('False complete engine report')
    result = dict(status='COMPLETE' if complete else raw.get('status', 'INCOMPLETE'),
                  score=benchmark.get('score') if complete else None, feasible=benchmark.get('feasible') if complete or benchmark.get('feasible') is False else None,
                  criteria=rows, coverage=dict(expected_criteria=len(criteria),
                  criterion_decisions_complete=complete, decided_criteria=sum(r.get('status') == 'DECIDED' for r in rows)),
                  issues=copy.deepcopy(raw.get('issues', [])), capability_errors=copy.deepcopy(raw.get('capability_errors', [])))
    if result['status'] == 'REJECTED_INPUT':
        from .submission_policy import apply
        worker = copy.deepcopy(raw)
        if not worker.get('issues') and worker.get('reason'): worker['issues'] = [dict(reason=worker['reason'])]
        result = apply(result, worker)
        # Benchmark policy decisions are explicit; original unmeasured rows and
        # physical coverage remain intact and must never masquerade as tests.
        result['benchmark_decisions'] = [dict(id=k, status='DECIDED', verdict='NO',
            points=0, weight=v['weight'], measured=False, decision_basis='BENCHMARK_POLICY',
            policy_id=result['scoring_policy']['id'],
            reason='Final submission rejected; see submission_rejection.issues') for k,v in criteria.items()]
        result['benchmark_coverage'] = dict(expected_criteria=len(criteria),
            decided_criteria=len(criteria), unresolved_criteria=[], criterion_decisions_complete=True,
            measured_criteria=0)
    return result


def compact_result(raw):
    """Small decision index with pointers to full immutable evidence."""
    brief = {k:copy.deepcopy(raw[k]) for k in ('status','error_type','reason','groups') if k in raw}
    for key in ('issues', 'capability_errors', 'naming_findings'):
        if key in raw:
            values = raw[key]
            brief[key] = values[:4] if isinstance(values, list) else values
            brief[key+'_total'] = len(values)
    for key in ('executed_jobs', 'cached_jobs'):
        if key in raw: brief[key+'_count'] = len(raw[key])
    if 'results' in raw:
        brief['remaining_jobs'] = [dict(id=r['id'],method=r.get('method'),status=r['status'],reason=r.get('reason'),error=r.get('error'))
                                   for r in raw['results'] if r.get('status') != 'DECIDED']
    if 'benchmark_report' in raw:
        report = raw['benchmark_report']
        brief['benchmark'] = {k:report.get(k) for k in ('status', 'score', 'feasible')}
        brief['criteria'] = [{k:r.get(k) for k in ('id','status','verdict','points','policy_id')} for r in report.get('criteria', [])]
    brief['full_result_available'] = True
    return brief


class Harness:
    def __init__(self, source, output, config, deadline, backend=None, api=None, keys=None):
        self.source, self.output = Path(source).resolve(), Path(output).resolve()
        if self.output.is_relative_to(self.source) or self.source.is_relative_to(self.output):
            raise ValueError('Separate immutable submission and evaluator output roots required')
        self.output.mkdir(parents=True, exist_ok=False)
        self.before = tree(self.source); self.binding = verify(); self.controller = controller_binding()
        self.rules = tree(ROOT/'packet'); self.config = copy.deepcopy(config); self.deadline = deadline
        from .harness_engine import dispatch
        self.backend = backend or dispatch; self.api, self.keys = api, keys
        self.raw = {}; self.prepared = None; self.view = self.source; self.view_hashes = self.before
        self.engine_started = False; self.preparations = 0; self.events = []; self.evidence = {}; self.cache = {}
        self.explanations = {}; self.finished = False; self.tool_calls = 0; self.agent_calls = 0; self.research_calls = 0
        self.research_done = False; self.source_batch = None; self.sourcing_row = None; self.source_reader = None; self.started = time.monotonic()
        imports()
        from registry import CRITERIA
        self.criteria = copy.deepcopy(CRITERIA)
        write(self.output/'launch.json', dict(protocol=VERSION, release=self.binding, controller_hashes=self.controller,
              input_hashes=self.before, rules_hashes=self.rules, evaluator=config['evaluator'], configuration=config))

    def integrity(self):
        if tree(self.source) != self.before or verify() != self.binding or controller_binding() != self.controller or tree(ROOT/'packet') != self.rules:
            raise IntegrityFailure('INTEGRITY_HALT: input, engine, controller or rule changed')
        if self.prepared and tree(self.view) != self.view_hashes: raise IntegrityFailure('INTEGRITY_HALT: interpretation view changed')

    def opening(self):
        return dict(protocol=VERSION, submission_files=list(self.before), rule_files=list(self.rules),
                    criteria={k:dict(weight=v['weight']) for k,v in self.criteria.items()},
                    existing_evidence=[dict(id=k,tool=v['tool']) for k,v in self.evidence.items()],
                    current_state=compact_result(self.raw), model=self.config['evaluator'],
                    instruction='Only investigate the remaining actionable gap. Engineering results are cached; do not re-explain decided criteria. Finish once no supported action remains.')

    def record(self, name, args, response):
        identity = digest(dict(tool=name, arguments=args, result=response, original_inputs=self.before))
        record = dict(id=identity, tool=name, arguments=args, result=response)
        if identity not in self.evidence:
            self.evidence[identity] = record; write(self.output/'evidence'/(identity+'.json'), record)
        self.events.append(dict(tool=name, arguments=args, evidence_id=identity, status=response.get('status')))
        write(self.output/'events.json', self.events)
        # Persist full evidence; keep expensive fields out of repeated prompts.
        small = compact_result(response) if name in ('run_checks', 'prepare_checks', 'refresh_catalog') else copy.deepcopy(response)
        if name == 'research_catalog':
            small={k:copy.deepcopy(response[k]) for k in ('status','policy_id','authority','sourcing_population','purchase_bom','instruction') if k in response}
            small['measurement_pointer']='/measured_parts'
            small['population_notes_pointer']='/population_notes'
            small['full_result_available']=True
        if len(json.dumps(small, allow_nan=False)) > 16000:
            small = {k:v for k,v in response.items() if k in ('status','issues','capability_errors','executed_jobs','cached_jobs','groups')}
            if 'results' in response:
                small['results'] = [{k:r.get(k) for k in ('id','method','status','verdict','reason','error')} for r in response['results']]
            small['full_result_available'] = True
        if len(json.dumps(small, allow_nan=False)) > 20000:
            small = dict(status=response.get('status'), full_result_available=True,
                         instruction='Use read_result with this evidence ID and a narrow JSON pointer')
        return dict(evidence_id=identity, result=small)

    def engine(self, name, args):
        before = tree(self.view)
        response = self.backend(self.view, self.output, self.output/'tools'/str(self.tool_calls).zfill(4), name, args, self.deadline)
        from .attempt_outcomes import protected
        if protected(response):
            raise IntegrityFailure('INTEGRITY_HALT: protected engineering worker failure '+str(response.get('error_type')))
        bound = response.get('binding', {})
        if (bound.get('inputs') != before or bound.get('release') != self.binding or bound.get('tool') != name
                or bound.get('arguments_sha256') != digest(args)):
            raise IntegrityFailure('INTEGRITY_HALT: tool response not bound to current inputs and engine')
        return response

    def call(self, name, arguments):
        self.integrity()
        from .sourcing_route import enabled,SOURCE_TOOLS
        if enabled(self.config) and name in SOURCE_TOOLS:
            raise ValueError('Sourcing uses the focused public-web session after the other 16 criteria resolve; use engineering tools for remaining gaps')
        if self.finished: raise ValueError('Evaluation already finalized')
        if time.monotonic() >= self.deadline: raise TimeoutError('Harness deadline')
        limits = self.config['agent_harness']
        if self.tool_calls >= limits['max_tool_calls']: raise TimeoutError('Harness tool-call cap')
        self.tool_calls += 1
        args = validate_call(name, arguments)
        key = digest(dict(tool=name, args=args, view=self.before if name == 'prepare_checks' else self.view_hashes))
        # Queries and identical preparation proposals are idempotent. run_checks
        # caching belongs to the engine because dependencies may have advanced.
        if name not in ('finish', 'run_checks', 'read_result') and key in self.cache:
            return dict(cached=True, **self.cache[key])
        if name == 'read_submission': response = readable(self.source, self.before, args)
        elif name == 'read_rule': response = readable(ROOT/'packet', self.rules, args)
        elif name == 'read_result':
            if args['evidence_id'] not in self.evidence: raise ValueError('Unknown evidence ID')
            value = pointer(self.evidence[args['evidence_id']]['result'], args['pointer'])
            if len(json.dumps(value, allow_nan=False)) > 24000: raise ValueError('Use a narrower evidence pointer')
            response = dict(value=value, original_evidence_id=args['evidence_id'])
        elif name in ('inspect_body', 'inspect_pair'): response = self.engine(name, args)
        elif name == 'prepare_checks':
            if self.engine_started: raise ValueError('Interpretation is frozen after engineering starts')
            if self.preparations >= limits['max_preparations']: raise ValueError('Interpretation preparation cap')
            from .harness_interpretation import create_view
            self.preparations += 1; target = self.output/'views'/str(self.preparations).zfill(2)
            receipt = create_view(self.source, target, args['normalizations'])
            self.view = target; self.view_hashes = receipt['interpreted_hashes']; self.prepared = receipt
            write(self.output/'interpretations'/(str(self.preparations).zfill(2)+'.json'), receipt)
            response = self.engine(name, {}); self.raw = response
            response['interpretation'] = receipt
        elif name == 'run_checks':
            if self.prepared is None: raise ValueError('Call prepare_checks first')
            self.engine_started = True
            response = self.engine(name, args)
            if self.sourcing_row is not None:
                from .agent_sourcing import apply
                response=apply(response,self.sourcing_row,self.criteria)
            self.raw = response
        elif name == 'research_catalog': response = self.research()
        elif name == 'read_source':
            if self.source_reader is None:
                from .source_reader import Reader
                self.source_reader = Reader(self.output/'agent_sources',self.deadline)
            response=self.source_reader.page(args['url'],args['start'],args['limit'])
        elif name == 'submit_sourcing_result':
            if self.sourcing_row is not None:raise ValueError('Sourcing already finalized')
            from .agent_sourcing import context, decision, apply
            ctx=context(self.raw)
            if self.source_reader is not None:self.source_reader.integrity()
            proposed=decision(ctx['sourcing_population'],args['units'],
                self.source_reader.records if self.source_reader else {}, self.config['evaluator'],
                self.before,self.criteria['SRC-01']['weight'])
            updated=apply(self.raw,proposed,self.criteria)
            self.sourcing_row=proposed; self.raw=updated
            write(self.output/'agent_sourcing_result.json',self.sourcing_row)
            write(self.output/'engineering_report.json',self.raw)
            response=dict(status='SOURCING_COMPLETE',criterion=self.sourcing_row,
                report=compact_result(self.raw), semantic_authority='EVALUATOR_AGENT')
        elif name == 'explain_criterion':
            if args['criterion'] not in self.criteria: raise ValueError('Unknown criterion')
            if not set(args['evidence_ids']) <= self.evidence.keys(): raise ValueError('Cited evidence was not obtained from this harness')
            self.explanations[args['criterion']] = copy.deepcopy(args)
            response = dict(status='RECORDED', decision_basis='AGENT_INTERPRETATION', measured_result_override=False)
        elif name == 'finish':
            response = self.finish(args['summary']); self.finished = True
        else: raise ValueError('Unimplemented tool')
        self.integrity()
        answer = self.record(name, args, response)
        self.cache[key] = answer
        return answer

    def research(self):
        from .agent_sourcing import context
        result=context(self.raw)
        self.research_done=True
        return dict(status='AGENT_SOURCING_REVIEW', **result)

    def finish(self, summary, failure=None):
        self.integrity()
        if failure is None and self.engine_started and self.raw.get('status') != 'REJECTED_INPUT':
            if any(r.get('id')=='catalog' and r.get('status')=='PENDING_AGENT' for r in self.raw.get('results',[])):
                raise ValueError('Astra must complete SRC-01 using submit_sourcing_result before finishing')
        try:
            report = report_from_raw(self.raw, self.criteria)
        except ValueError as exc:
            raise RuntimeError('ENGINE_REPORT_INTEGRITY: ' + str(exc)) from exc
        if failure:
            report.update(status='EVALUATOR_ERROR', score=None, feasible=False if report.get('feasible') is False else None, failure=failure)
            report['coverage']['criterion_decisions_complete'] = False
        report.update(schema='mechascent-agent-led-evaluation-v1', protocol=VERSION, summary=summary,
            evaluator=self.config['evaluator'], release=self.binding, input_hashes=self.before,
            interpretation=self.prepared, agent_explanations=self.explanations,
            elapsed_seconds=time.monotonic()-self.started, paid_calls=self.agent_calls+self.research_calls,
            controller_calls=self.agent_calls, research_calls=self.research_calls, tool_calls=self.tool_calls,
            evidence_ids=list(self.evidence), engine_report=str(self.output/'engineering_report.json') if (self.output/'engineering_report.json').exists() else None)
        if hasattr(self,'sourcing_session_result'):
            report['sourcing_session']=copy.deepcopy(self.sourcing_session_result)
        from .feedback import make, render
        # Save early admission outcomes too, without claiming mechanical jobs ran.
        write(self.output/'engineering_report.json', self.raw)
        report['engine_report'] = str(self.output/'engineering_report.json')
        report['diagnostics'] = make(report, self.raw)
        write(self.output/'feedback.json', report['diagnostics'])
        (self.output/'feedback.txt').write_text(render(report['diagnostics']))
        write(self.output/'result.json', report)
        return report


def evaluate(source, output, config, api, keys):
    """Native tool conversation with the selected evaluator model and effort."""
    from .api import native_provider
    from .agent.providers import Adapter
    spec = config['evaluator']; deadline = time.monotonic()+spec['seconds']
    harness = Harness(source, output, config, deadline, api=api, keys=keys)
    usage = dict(input=0, cached_input=0, output=0); stage = 'deterministic_tools'
    try:
        if config.get('deterministic_first', False):
            from .harness_interpretation import deterministic_proposals
            harness.call('prepare_checks', {'normalizations': deterministic_proposals(source)})
            if harness.raw.get('status') == 'READY' or harness.raw.get('independent_checks_available'):
                harness.call('run_checks', {'group': 'all'})
            write(harness.output/'usage.json', dict(usage=usage, agent_calls=0, research_calls=0))
            if harness.raw.get('status') in ('COMPLETE', 'REJECTED_INPUT'):
                return harness.finish('Reusable checks completed; no evaluator model call was necessary.')
            if harness.raw.get('error_type') or any(r.get('error') for r in harness.raw.get('results', [])):
                return harness.finish('Evaluator implementation failure retained for separate versioned repair.',
                    dict(stage=stage, error_type='ENGINE_IMPLEMENTATION_ERROR', reason='Original tool failure; no opinion call can repair frozen code.'))
        from .sourcing_route import enabled,finish_if_ready,SOURCE_TOOLS
        stage = 'focused_sourcing'
        focused=finish_if_ready(harness,usage)
        if focused is not None:return focused
        stage = 'agent'
        definitions=[t for t in TOOLS if not enabled(config) or t['name'] not in SOURCE_TOOLS]
        adapter = Adapter(native_provider(spec['provider']), spec['model'], keys[spec['provider']], SYSTEM,
                          json.dumps(harness.opening(), allow_nan=False), definitions, spec['reasoning'])
        while not harness.finished:
            stage='focused_sourcing'
            focused=finish_if_ready(harness,usage)
            if focused is not None:return focused
            if time.monotonic() >= deadline: raise TimeoutError('Evaluation deadline')
            if harness.agent_calls >= config['agent_harness']['max_agent_calls']: raise TimeoutError('Evaluator call cap')
            if usage['input']+usage['output'] >= spec['gross_tokens'] or usage['input']-usage['cached_input']+usage['output'] >= spec['effective_tokens']:
                raise TimeoutError('Evaluator token cap')
            harness.integrity(); path, body = adapter.payload(spec['max_output_tokens'])
            harness.agent_calls += 1; stage = 'transport'
            response = api.request(native_provider(spec['provider']), keys[spec['provider']], path, body, deadline, threading.Event(), True)
            for key in usage: usage[key] += response['usage'].get(key, 0)
            adapter.accept(response); calls = response.get('calls', []); stage = 'tools'
            if not calls:
                # Text is never parsed as an alternative action protocol.
                adapter.history.append(dict(role='user', content='Use a declared native function tool. Tool arguments are exactly its schema; call finish to publish the report.'))
                continue
            replies = []
            for call in calls:
                if harness.finished:
                    replies.append((call['id'], dict(status='NOT_EXECUTED', reason='Earlier finish in this response finalized the evaluation')))
                    continue
                try:
                    reply = harness.call(call['name'], call['arguments'])
                except (ValueError, KeyError, IndexError) as exc:
                    from .harness_protocol import BY_NAME
                    reply = dict(status='REJECTED_TOOL_ARGUMENTS', reason=str(exc),
                                 expected_native_schema=BY_NAME.get(call['name'], {}).get('parameters'))
                    harness.record('invalid_native_action', dict(name=call['name'], arguments=call['arguments']), reply)
                replies.append((call['id'], reply))
            adapter.results(replies)
            write(harness.output/'usage.json', dict(usage=usage, agent_calls=harness.agent_calls, research_calls=harness.research_calls))
        return read(harness.output/'result.json')
    except Exception as exc:
        failure = dict(stage=stage, error_type=type(exc).__name__,
            reason='Provider/budget transport failed; inspect credential-free accounting receipts.' if stage == 'transport' else str(exc), score=None)
        write(harness.output/'failure.json', failure)
        try:
            return harness.finish('Evaluation stopped; original tool evidence and failure retained.', failure)
        except Exception as final_error:
            # An integrity failure must not prevent writing its terminal report.
            report = report_from_raw({}, harness.criteria)
            report.update(schema='mechascent-agent-led-evaluation-v1', status='EVALUATOR_ERROR', score=None,
                failure=failure, finalization_error=dict(type=type(final_error).__name__, reason=str(final_error)),
                elapsed_seconds=time.monotonic()-harness.started, paid_calls=harness.agent_calls+harness.research_calls,
                input_hashes=harness.before, release=harness.binding, evidence_ids=list(harness.evidence))
            write(harness.output/'result.json', report)
            return report
