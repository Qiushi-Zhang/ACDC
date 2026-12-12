import copy
import json
import math
from pathlib import Path
from .agent.chat_design import DESIGN_PROVIDERS

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT/'release.lock.json').is_file():
    ROOT = Path(__file__).resolve().parent/'bundle'

def read(path):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError('Duplicate JSON key: ' + k)
            result[k] = v
        return result
    return json.loads(Path(path).read_text(), object_pairs_hook=pairs,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))

def models():
    return read(ROOT / 'config/models.json')

def validate(c):
    c = copy.deepcopy(c)
    if c.get('report_score_policy') is None:c['report_score_policy']='rss-pre-exp-verified-credit-v1'
    if c.get('report_score_policy')!='rss-pre-exp-verified-credit-v1':
        raise ValueError('Unknown report score policy')
    if 'deterministic_first' in c and type(c['deterministic_first']) is not bool:
        raise ValueError('deterministic_first must be a boolean')
    if c.get('evaluation_mode', 'programmatic') not in ('programmatic', 'agent_led', 'typed_programmatic'):
        raise ValueError('Unknown evaluation mode')
    if c.get('evaluation_mode') in ('agent_led','typed_programmatic'):
        bounds = c.get('agent_harness', {})
        limits = {'max_agent_calls':64, 'max_tool_calls':256, 'max_preparations':3, 'max_research_calls':16}
        if set(bounds) != set(limits): raise ValueError('Explicit agent harness limits required')
        for key, maximum in limits.items():
            if type(bounds[key]) is not int or not 1 <= bounds[key] <= maximum:
                raise ValueError('Invalid agent harness limit: ' + key)
        for key in ('gross_tokens', 'effective_tokens'):
            if type(c.get('evaluator', {}).get(key)) is not int or c['evaluator'][key] <= 0:
                raise ValueError('Agent-led evaluator needs a token cap: ' + key)
    if c.get('sourcing_mode','legacy-agent') not in ('legacy-agent','focused-public-web-v1'):
        raise ValueError('Unknown sourcing mode')
    if c.get('sourcing_mode')=='focused-public-web-v1':
        if c.get('evaluation_mode') not in ('agent_led','typed_programmatic') or c.get('evaluator',{}).get('provider')!='openai':
            raise ValueError('Focused public-web sourcing requires an OpenAI agent-led evaluator; no silent model substitution')
    if c.get('schema') != 'mechascent-experiment-v1':
        raise ValueError('Unsupported experiment schema')
    if type(c.get('revisions')) is not int or not 0 <= c['revisions'] <= 100:
        raise ValueError('revisions must be an integer; total designs = revisions + 1')
    if c.get('release_sha256') != read(ROOT / 'release.lock.json')['source_sha256']:
        raise ValueError('This package only executes its hash-bound evaluator release')
    if c.get('feedback') != 'best_so_far_with_all_prior_feedback':
        raise ValueError('Unsupported hillclimbing protocol')
    caps = c.get('provider_caps_usd', {})
    designer_provider = c.get('designer', {}).get('provider')
    expected = {'openai', designer_provider} if designer_provider in DESIGN_PROVIDERS else {'openai', 'anthropic'}
    if not isinstance(caps, dict) or caps.keys() != expected:
        raise ValueError('Independent policies for the selected providers are required')
    for v in c['provider_caps_usd'].values():
        if v is not None and (type(v) not in (int, float) or not math.isfinite(v) or v <= 0):
            raise ValueError('Positive finite provider cap or explicit null for uncapped required')
    for role in ('designer', 'evaluator'):
        spec = c[role]
        m = models().get(spec.get('model'))
        if not m or spec.get('provider') != m['provider']:
            raise ValueError('Unknown model/provider for ' + role)
        if role == 'evaluator' and m['provider'] in DESIGN_PROVIDERS:
            raise ValueError('Chat Completions models are available for design only')
        if spec.get('reasoning') not in m['efforts']:
            raise ValueError('Unsupported reasoning effort for ' + spec['model'])
        for k, lo, hi in [('seconds', 1, 7200), ('max_output_tokens', 256, 128000)]:
            if type(spec.get(k)) is not int or not lo <= spec[k] <= hi:
                raise ValueError('Invalid ' + role + ' ' + k)
    for k in ('effective_tokens', 'gross_tokens', 'memory_gib'):
        if type(c['designer'].get(k)) is not int or c['designer'][k] <= 0:
            raise ValueError('Invalid designer resource limit: ' + k)
    if c.get('transport_retries') != 0:
        raise ValueError('No automatic paid retries; uncertain spend remains reserved')
    limits=c.get('information_limits')
    if not isinstance(limits,dict) or set(limits)!={'max_calls','max_calls_per_gap','max_proposals_per_gap'}:
        raise ValueError('Explicit information resolution bounds required')
    for key,hi in [('max_calls',32),('max_calls_per_gap',16),('max_proposals_per_gap',4)]:
        if type(limits[key]) is not int or not 1<=limits[key]<=hi:raise ValueError('Invalid information limit')
    return c

def load(path):
    return validate(read(path))

def select(c, role, model=None, reasoning=None):
    c = copy.deepcopy(c)
    if model:
        if model not in models():
            raise ValueError('Choose a model from `mechascent models`')
        c[role]['model'] = model
        c[role]['provider'] = models()[model]['provider']
    if reasoning:
        c[role]['reasoning'] = reasoning
    return validate(c)
