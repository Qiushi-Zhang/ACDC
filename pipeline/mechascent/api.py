"""Memory-only native transport; one durable reserve per inference dispatch."""
import copy
import threading
import time
import uuid
from decimal import Decimal
from pathlib import Path
from .config import ROOT, models
from .files import write, digest
from .release import imports
from .agent import providers
from .agent.chat_design import CHAT_PATH, DESIGN_PROVIDERS, chat_output_parameter, input_reserve, thinking_parameters
from .attempt_outcomes import IntegrityFailure

def native_provider(provider):
    return 'claude' if provider == 'anthropic' else provider

def ceiling(model, tokens, maximum):
    m = models()[model]
    if type(tokens) is not int or type(maximum) is not int or tokens < 0 or not 1 <= maximum <= 128000:
        raise ValueError('Invalid token reservation')
    if tokens + maximum > m['context'] or tokens > m.get('input_limit', m['context']):
        raise ValueError('Context limit exceeded before dispatch')
    im = m['long_input'] if tokens > m['long_threshold'] else 1
    om = m['long_output'] if tokens > m['long_threshold'] else 1
    # Reserve all input at the higher cache-write rate; no cache-hit promise.
    return (Decimal(tokens) * Decimal(str(max(m['input'], m['cache_write']))) * im
            + Decimal(maximum) * Decimal(str(m['output'])) * Decimal(str(om))) / 1000000 * Decimal(str(m['regional_multiplier']))

def cost(model, usage):
    m = models()[model]
    i, o = usage['input'], usage['output']
    r, w = usage.get('cached_input', 0), usage.get('cache_write_input', 0)
    if any(type(x) is not int or x < 0 for x in (i, o, r, w)) or r + w > i:
        raise ValueError('Invalid measured usage')
    im = m['long_input'] if i > m['long_threshold'] else 1
    om = m['long_output'] if i > m['long_threshold'] else 1
    return (Decimal(i-r-w)*Decimal(str(m['input']))*im + Decimal(r)*Decimal(str(m['cache_read']))*im
            + Decimal(w)*Decimal(str(m['cache_write']))*im + Decimal(o)*Decimal(str(m['output']))*Decimal(str(om))) / 1000000 * Decimal(str(m['regional_multiplier']))

class BudgetedAPI:
    def __init__(self, ledger_path, caps, output, transport=providers.request):
        imports()
        from .budget import BudgetLedger
        self.ledger = BudgetLedger(ledger_path, caps)
        self.output = Path(output)
        self.transport = transport

    def request(self, provider, key, path, body, deadline, cancel, stream=True, tick=lambda: None,
                *, input_count_mode='native'):
        model = body['model']; m = models()[model]
        if native_provider(m['provider']) != provider:
            raise ValueError('Model/provider mismatch')
        chat_designer = provider in DESIGN_PROVIDERS
        if chat_designer:
            effort = body.get('reasoning_effort')
            if (not stream or body.get('stream_options', {}).get('include_usage') is not True
                    or any(tool.get('type') != 'function' for tool in body.get('tools', []))
                    or any(body.get(k) != v for k, v in thinking_parameters(provider, effort).items())):
                raise ValueError('Chat designers require streaming usage, local tools and the selected thinking policy')
        else:
            effort = body.get('reasoning', {}).get('effort') if provider == 'openai' else body.get('output_config', {}).get('effort')
        if effort not in m['efforts']:
            raise ValueError('Unsupported effort')
        expected_path = CHAT_PATH if chat_designer else '/responses' if provider == 'openai' else '/messages'
        if path != expected_path:
            raise ValueError('Only native inference endpoints are allowed here')
        output_parameter = 'max_output_tokens' if provider == 'openai' else chat_output_parameter(model)
        maximum = body[output_parameter]
        web = [t for t in body.get('tools', []) if t.get('type') == 'web_search']
        web_cap = body.get('max_tool_calls', 0) if web else 0
        if web and (provider != 'openai' or type(web_cap) is not int or not 1 <= web_cap <= 16):
            raise ValueError('Hosted search requires explicit bounded native tool calls')
        if chat_designer and input_count_mode == 'native':
            input_count_mode = 'byte_upper_reserve'
            reserve_tokens = input_reserve(body)
        elif input_count_mode == 'native':
            count_body = {k:v for k,v in body.items() if k in (
                ('model','instructions','input','tools','reasoning') if provider=='openai' else
                ('model','system','messages','tools','thinking'))}
            count_path = '/responses/input_tokens' if provider == 'openai' else '/messages/count_tokens'
            counted = self.transport(provider, key, count_path, count_body, deadline, cancel, False, tick=tick)
            tokens = counted['input_tokens']
            if type(tokens) is not int or tokens < 0:
                raise ValueError('Invalid input-token count')
            # Existing native-count reservation includes bounded hosted retrieval.
            reserve_tokens = tokens + 128 + (128000 if web else 0)
        elif input_count_mode == 'context_ceiling':
            if provider != 'openai':
                raise ValueError('Context-ceiling mode is supported only for OpenAI')
            if type(maximum) is not int or not 1 <= maximum <= 128000:
                raise ValueError('Invalid output-token reservation')
            # No counting endpoint, estimate, history rewrite, or retry. Reserve
            # the whole configured input allowance, including hosted retrieval.
            # This is a monetary ceiling, NOT measured or estimated token usage.
            # The inference endpoint still enforces its native context limit.
            reserve_tokens = m['context'] - maximum
        else:
            raise ValueError('Unknown input-count mode')
        web_fee_reserve = Decimal(web_cap) * Decimal('0.01') * Decimal(str(m['regional_multiplier']))
        reserved = ceiling(model, reserve_tokens, maximum) + web_fee_reserve
        identity = 'experiment_' + uuid.uuid4().hex
        folder = self.output / identity; folder.mkdir(parents=True, exist_ok=False)
        write(folder/'request.json', body)
        self.ledger.reserve(identity, m['provider'], model, reserved)
        write(folder/'reservation.json', dict(id=identity, model=model, effort=effort,
              input_token_ceiling=reserve_tokens, output_token_ceiling=maximum, hosted_tool_cap=web_cap,
              input_count_mode=input_count_mode, input_tokens_measured_before_dispatch=input_count_mode=='native',
              hosted_fee_reserved_usd=str(web_fee_reserve), reserved_usd=str(reserved)))
        settled = False
        try:
            response = self.transport(provider, key, path, copy.deepcopy(body), deadline, cancel, stream, tick=tick)
            write(folder/'response.json', response)
            if stream:
                usage = response['usage']; meta = response.get('metadata', {})
            else:
                usage = providers.usage(provider, response['usage']); meta = response
            if meta.get('model') != model:
                if chat_designer:
                    raise IntegrityFailure('Returned Chat Completions model differs from the selected model')
                raise ValueError('Returned model mismatch')
            if provider == 'openai' and meta.get('reasoning', {}).get('effort') != effort:
                raise ValueError('Returned reasoning effort mismatch')
            native = response.get('native', []) if stream else response.get('output', [])
            web_actions = [x for x in native if isinstance(x, dict) and x.get('type') == 'web_search_call'] if isinstance(native, list) else []
            if len(web_actions) > web_cap:
                raise ValueError('Hosted tool count exceeded reserved limit')
            # Validate measured token usage even when hosted billing is incomplete.
            token_cost = cost(model, usage)
            if chat_designer and (usage['input'] > reserve_tokens or usage['output'] > maximum):
                self.ledger.settle(identity, token_cost, digest(response))
                settled = True
                raise ValueError('Measured Chat Completions usage exceeded its token reservation')
            known = ('search','open_page','find_in_page')
            action_types = [(x.get('action') or {}).get('type') if isinstance(x.get('action'), dict) else None for x in web_actions]
            unknown = [x for x,t in zip(web_actions,action_types) if t not in known]
            search_actions = action_types.count('search')
            web_cost = Decimal(search_actions) * Decimal('0.01') * Decimal(str(m['regional_multiplier']))
            if unknown:
                # A completed native result can remain usable without a priced
                # tool subtype. Never invent its subtype/fee or release reserve.
                if any(x.get('status') != 'completed' or not isinstance(x.get('id'),str) or not x['id'] for x in unknown):
                    raise ValueError('Unidentifiable or unfinished hosted web action')
                if token_cost + web_cost > reserved:
                    raise ValueError('Known usage exceeds pre-dispatch reservation')
                self.ledger.mark_uncertain(identity)
                write(folder/'accounting_uncertain.json', dict(id=identity, status='UNCERTAIN_HOSTED_TOOL_COST',
                    usage=usage, estimated_usd=None, known_token_usd=str(token_cost),
                    known_hosted_search_usd=str(web_cost), retained_reserved_usd=str(reserved),
                    requested_model=model, requested_effort=effort, hosted_web_actions=len(web_actions),
                    unknown_hosted_items=unknown, response_sha256=digest(response),
                    reason='Unpriced hosted action metadata; full reservation retained, not measured spend'))
                return response
            actual = token_cost + web_cost
            self.ledger.settle(identity, actual, digest(response)); settled = True
            write(folder/'accounting.json', dict(id=identity, usage=usage, estimated_usd=str(actual),
                requested_model=model, requested_effort=effort, hosted_search_actions=search_actions, hosted_web_actions=len(web_actions), hosted_search_usd=str(web_cost), response_sha256=digest(response)))
            return response
        except BaseException as exc:
            if not settled and not self.ledger.snapshot()['accounting_fault']:
                self.ledger.mark_uncertain(identity)
            write(folder/'failure.json', dict(error_type=type(exc).__name__, settled=settled,
                phase='inference_or_receipt_validation', endpoint=path,
                http_status=getattr(exc, 'status', None)))
            raise

class SelectedEvidenceTransport:
    """Frozen evidence tools inject their default medium; explicit run policy wins.

    Actual model/effort are bound in each native request and independently decoded
    receipt. This changes configuration only, not prompts, validators or scoring.
    """
    def __init__(self, spec, api, keys):
        self.spec, self.api, self.keys = spec, api, keys

    def call(self, kind, model, problem, request_id, deadline, max_output=4096, effort='medium'):
        if model != self.spec['model'] or kind not in ('choose_action', 'catalog_extract', 'design_information'):
            raise ValueError('Unconfigured evidence request')
        imports()
        from supervisor.client import PLANNER_SYSTEM, normalize
        from catalog_context_binding import PROMPT_SHA256
        import hashlib
        from .information import SYSTEM as INFORMATION_SYSTEM
        system = (PLANNER_SYSTEM if kind == 'choose_action' else INFORMATION_SYSTEM if kind == 'design_information'
                  else (ROOT/'config/catalog_prompt.txt').read_text())
        if kind == 'catalog_extract' and hashlib.sha256(system.encode()).hexdigest() != PROMPT_SHA256:
            raise ValueError('Frozen catalog instructions changed')
        provider = self.spec['provider']; effective = self.spec['reasoning']
        maximum = min(max_output, self.spec['max_output_tokens'])
        if provider == 'openai':
            body = dict(model=model, input=[dict(role='developer',content=system),
                dict(role='user',content=__import__('json').dumps(problem,sort_keys=True,separators=(',',':')))],
                reasoning=dict(effort=effective), service_tier='default', store=False,
                max_output_tokens=maximum, stream=False)
            path = '/responses'
        else:
            body = dict(model=model, system=system, messages=[dict(role='user',content=__import__('json').dumps(problem,sort_keys=True,separators=(',',':')))],
                thinking=dict(type='adaptive'), output_config=dict(effort=effective), max_tokens=maximum, stream=False)
            path = '/messages'
        raw = self.api.request(native_provider(provider), self.keys[provider], path, body, deadline, threading.Event(), False)
        normalized = normalize(provider, raw)
        if not normalized['complete']:
            raise ValueError('Incomplete evidence response')
        receipt = dict(protocol='budgeted-json-v1', provider=provider, requested_model=model,
            requested_effort=effective, request_sha256=digest(body), response_sha256=digest(raw),
            usage=normalized['usage'], configured_effort_overrides_library_default=effort)
        return dict(exchange=dict(request=body,response=raw,receipt=receipt))

    def information(self, problem, deadline):
        exchange=self.call('design_information',self.spec['model'],problem,digest(problem),deadline)['exchange']
        from catalog_transcript import decode
        system,replayed,value=decode(exchange['request'],exchange['response'],exchange['receipt'])
        from .information import SYSTEM
        if system!=SYSTEM or replayed!=problem:raise ValueError('Information request/receipt binding mismatch')
        return value
