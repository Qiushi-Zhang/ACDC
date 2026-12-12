"""Provider-neutral transcript checks. Model identity is provenance, not truth.

No model is allowed to replace independent source/quote/variant validation.
Old frozen transcripts remain readable; new transcripts bind the budgeted
transport request and native response to a usage receipt.
"""
import hashlib
import json
import re


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def parse(text):
    def pairs(rows):
        out = {}
        for k,v in rows:
            if k in out: raise ValueError('Duplicate JSON field')
            out[k] = v
        return out
    def nonfinite(_): raise ValueError('Nonfinite JSON')
    return json.loads(text, object_pairs_hook=pairs, parse_constant=nonfinite)


def parse_output(text, audit=None):
    """Lossless syntax normalization only, never repair or invent field values.

    Accept one complete JSON fence and surrounding object-key whitespace.
    Values (including quotes), duplicate keys and extra commentary stay strict.
    A normalization collision is rejected, even when values happen to agree.
    """
    repairs=[];source=text.strip()
    match=re.fullmatch(r'```(?:json)?[ \t]*\r?\n([\s\S]*)\r?\n```',source)
    if match:source=match.group(1);repairs.append('REMOVED_SINGLE_JSON_FENCE')
    value=parse(source)
    def clean(obj):
        if isinstance(obj,list):return [clean(v) for v in obj]
        if not isinstance(obj,dict):return obj
        result={}
        for key,val in obj.items():
            new=key.strip()
            if new in result:raise ValueError('Object keys collide after whitespace normalization')
            if new!=key:repairs.append('TRIMMED_OBJECT_KEY_WHITESPACE')
            result[new]=clean(val)
        return result
    value=clean(value)
    if audit is not None:audit.extend(repairs)
    return value


def decode(sent, result, receipt=None, format_audit=None):
    model = sent.get('model')
    if not isinstance(model, str) or not model.strip():
        raise ValueError('Requested model identity missing')
    if receipt is None:
        # Original OpenAI normalized transport. No design/model-specific
        # engineering behavior; retain exact requested/returned effort equality.
        messages = sent.get('input', [])
        if len(messages) != 2 or [m.get('role') for m in messages] != ['developer','user']:
            raise ValueError('Unexpected catalog messages')
        if result.get('stop') != 'completed' or result.get('calls'):
            raise ValueError('Incomplete or tool-bearing catalog response')
        meta = result.get('metadata', {})
        effort = sent.get('reasoning', {}).get('effort')
        if not effort or meta.get('model') != model or meta.get('reasoning', {}).get('effort') != effort:
            raise ValueError('Requested/returned model or effort mismatch')
        return messages[0]['content'], parse(messages[1]['content']), parse_output(result['text'],format_audit)
    if receipt.get('protocol') != 'budgeted-json-v1' or receipt.get('requested_model') != model:
        raise ValueError('Unrecognized transport receipt')
    if receipt.get('request_sha256') != digest(sent) or receipt.get('response_sha256') != digest(result):
        raise ValueError('Transport receipt does not bind exact exchange')
    if result.get('model') != model or not isinstance(result.get('usage'), dict):
        raise ValueError('Model identity or provider usage missing')
    provider = receipt.get('provider')
    if provider == 'openai':
        messages = sent.get('input', [])
        if len(messages) != 2 or [m.get('role') for m in messages] != ['developer','user']:
            raise ValueError('Unexpected OpenAI catalog messages')
        effort = sent.get('reasoning', {}).get('effort')
        if not effort or (result.get('reasoning') or {}).get('effort') != effort or receipt.get('requested_effort') != effort:
            raise ValueError('Effort mismatch')
        if result.get('status') != 'completed' or any(m.get('type') not in ('message','reasoning') for m in result.get('output', [])):
            raise ValueError('Incomplete or tool-bearing response')
        text = '\n'.join(c['text'] for m in result.get('output', []) if m.get('type') == 'message'
                         for c in m.get('content', []) if c.get('type') == 'output_text')
        system, content = messages[0]['content'], messages[1]['content']
    elif provider == 'anthropic':
        messages = sent.get('messages', [])
        if len(messages) != 1 or messages[0].get('role') != 'user' or not isinstance(sent.get('system'), str):
            raise ValueError('Unexpected Anthropic catalog messages')
        if result.get('stop_reason') != 'end_turn' or any(c.get('type') not in ('text','thinking','redacted_thinking') for c in result.get('content', [])):
            raise ValueError('Incomplete or tool-bearing response')
        if receipt.get('requested_effort') != sent.get('output_config', {}).get('effort'):
            raise ValueError('Requested effort receipt mismatch')
        # Anthropic does not echo effort; record requested effort, never invent
        # a provider confirmation. Facts are validated identically either way.
        text = '\n'.join(c['text'] for c in result.get('content', []) if c.get('type') == 'text')
        system, content = sent['system'], messages[0]['content']
    else:
        raise ValueError('Unsupported provider protocol')
    return system, parse(content), parse_output(text,format_audit)
