"""Versioned provider transport with explicit residency and hard deadlines.

The existing gateway remains untouched. Profiles are trusted startup settings,
never model-supplied endpoints. Regional costs include the documented uplift.
"""
from copy import deepcopy
from decimal import Decimal
import multiprocessing
from pathlib import Path
import time

from .client import normalize, parse_json, payload
from .loop import canonical, digest
from .pricing import MODELS, ceiling, measured_cost

PROFILES = {
    'openai_global': ('openai', 'https://api.openai.com/v1/responses', Decimal('1')),
    'openai_us': ('openai', 'https://us.api.openai.com/v1/responses', Decimal('1.10')),
    'openai_eu': ('openai', 'https://eu.api.openai.com/v1/responses', Decimal('1.10')),
    'anthropic_global': ('anthropic', 'https://api.anthropic.com/v1/messages', Decimal('1')),
}
SAFE_CODES = frozenset({'invalid_api_key','incorrect_hostname','model_not_found',
    'unsupported_parameter','unsupported_value','invalid_request_error',
    'insufficient_quota','rate_limit_exceeded','permission_denied','authentication_error'})
SAFE_PARAMS = frozenset({'model','service_tier','store','stream','reasoning','reasoning.effort',
    'prompt_cache_options','max_output_tokens','input','prompt_cache_options.ttl',
    'prompt_cache_options.mode'})


def error_metadata(status, body):
    error = body.get('error', {}) if isinstance(body, dict) else {}
    if not isinstance(error, dict): error = {}
    return dict(http_status=int(status),
                code=error.get('code') if error.get('code') in SAFE_CODES else None,
                type=error.get('type') if error.get('type') in SAFE_CODES else None,
                param=error.get('param') if error.get('param') in SAFE_PARAMS else None)


class ProviderFailure(RuntimeError):
    def __init__(self, metadata):
        self.metadata = metadata
        super().__init__('Provider request rejected; safe metadata available')


def _http_child(pipe, profile, key, body):
    import requests
    provider, endpoint, _ = PROFILES[profile]
    headers = {'Content-Type':'application/json'}
    if provider == 'openai': headers['Authorization'] = 'Bearer '+key
    else: headers.update({'x-api-key':key, 'anthropic-version':'2023-06-01'})
    try:
        with requests.post(endpoint, headers=headers, json=body,
                           allow_redirects=False, timeout=(20,180)) as response:
            if response.status_code != 200:
                try: data = response.json()
                except ValueError: data = {}
                pipe.send(('error', error_metadata(response.status_code, data)))
            else: pipe.send(('result', response.json()))
    except BaseException as exc:
        # Do not return arbitrary exception text, headers, or credentials.
        pipe.send(('error', dict(http_status=0, exception_type=type(exc).__name__)))
    finally: pipe.close()


def wait_child(target, args, deadline):
    if time.monotonic() >= deadline: raise TimeoutError('Deadline reached before dispatch')
    ctx = multiprocessing.get_context('spawn')
    parent, child = ctx.Pipe(duplex=False)
    process = ctx.Process(target=target, args=(child,*args), daemon=True)
    process.start(); child.close()
    try:
        while time.monotonic() < deadline:
            if parent.poll(min(.1, max(0, deadline-time.monotonic()))):
                kind, value = parent.recv()
                if kind == 'result': return value
                if kind == 'error': raise ProviderFailure(value)
                raise RuntimeError('Unknown transport event')
            if not process.is_alive(): raise RuntimeError('Transport exited without a complete result')
        raise TimeoutError('Hard API deadline reached')
    finally:
        if process.is_alive(): process.terminate()
        process.join(.5)
        if process.is_alive(): process.kill(); process.join(.5)
        parent.close()


def http(profile, key, body, deadline):
    if profile not in PROFILES: raise ValueError('Unapproved provider profile')
    return wait_child(_http_child, (profile,key,body), deadline)


class Client:
    def __init__(self, ledger, output, keys, *, profiles, transport=http):
        if not isinstance(profiles,dict) or any(p not in PROFILES or PROFILES[p][0]!=provider
                                               for provider,p in profiles.items()):
            raise ValueError('Trusted provider/region profile required')
        self.ledger=ledger; self.output=Path(output); self.keys=dict(keys)
        self.profiles=dict(profiles); self.transport=transport

    def call(self, request_id, model, system, problem, deadline, max_output=4096, effort='medium'):
        if time.monotonic() >= deadline: raise TimeoutError('Deadline reached before reservation')
        provider=MODELS[model].provider
        profile=self.profiles[provider]; _,endpoint,factor=PROFILES[profile]
        key=self.keys.get(provider)
        if not isinstance(key,str) or not key: raise ValueError('Missing memory-only provider credential')
        body=payload(model,system,problem,max_output,effort)
        folder=self.output/digest(request_id); folder.mkdir(parents=True,exist_ok=False)
        (folder/'request.json').write_text(canonical(body)+'\n')
        reserved=ceiling(model,max_output)*factor
        (folder/'transport.json').write_text(canonical(dict(profile=profile,endpoint=endpoint,
            pricing_multiplier=str(factor),reserved_usd=str(reserved),
            pricing_source='https://developers.openai.com/api/docs/pricing' if provider=='openai'
            else 'https://platform.claude.com/docs/en/about-claude/pricing'))+'\n')
        self.ledger.reserve(request_id,provider,model,reserved)
        settled=False
        try:
            response=self.transport(profile,key,deepcopy(body),deadline)
            (folder/'response.json').write_text(canonical(response)+'\n')
            result=normalize(provider,response)
            if result['metadata']['model']!=model:
                raise ValueError('Returned model mismatch; reservation retained')
            cost=measured_cost(model,result['usage'])*factor
            self.ledger.settle(request_id,cost,digest(response)); settled=True
            (folder/'receipt.json').write_text(canonical(dict(protocol='budgeted-json-v1',
                provider=provider,requested_model=model,requested_effort=effort,
                request_sha256=digest(body),response_sha256=digest(response),
                usage=result['usage'],estimated_usd=str(cost),reserved_usd=str(reserved),
                profile=profile,endpoint=endpoint,pricing_multiplier=str(factor)))+'\n')
            if provider=='openai' and (result['metadata']['reasoning'] or {}).get('effort')!=effort:
                raise ValueError('Returned effort mismatch')
            if not result['complete']: raise ValueError('Incomplete response or unapproved tools')
            return parse_json(result['text'])
        except BaseException as exc:
            if not settled and not self.ledger.snapshot()['accounting_fault']:
                self.ledger.mark_uncertain(request_id)
            failure=dict(error_type=type(exc).__name__,usage_settled=settled)
            if isinstance(exc,ProviderFailure): failure['provider_error']=exc.metadata
            (folder/'failure.json').write_text(canonical(failure)+'\n')
            raise
