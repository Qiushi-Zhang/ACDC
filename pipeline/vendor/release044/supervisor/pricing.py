"""Pinned public standard/global API prices verified 2026-11-25.

Only text, no hosted tools, no regional/priority premiums. Monetary costs derived
from measured provider tokens are estimates at these rates, not invoices.
Reserve the ENTIRE supported context at the highest applicable cache/input rate
before each call. This is intentionally stronger than a guessed token count.
"""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Model:
    provider: str
    context: int
    input_rate: str
    cached_rate: str
    output_rate: str
    long_threshold: int
    long_input_multiplier: str
    long_output_multiplier: str


MODELS = {
    'gpt-6-luna': Model('openai', 1050000, '.10', '.01', '.50', 272000, '2', '1.5'),
    'gpt-6.2-sol': Model('openai', 1050000, '2', '.10', '10', 272000, '2', '1.5'),
    'claude-haiku-5-5': Model('anthropic', 1000000, '.10', '.01', '.50', 100000, '5', '5'),
    'claude-sonnet-5-5': Model('anthropic', 1000000, '2', '.10', '10', 1000000, '1', '1'),
}
SOURCES = {
    'openai': 'https://developers.openai.com/api/docs/pricing',
    'anthropic': 'https://platform.claude.com/docs/en/about-claude/pricing',
}


def natural(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError('Nonnegative integer token count required')
    return value


def ceiling(model, max_output):
    m = MODELS[model]
    if not 1 <= natural(max_output) <= 8192:
        raise ValueError('Development calls are capped at 8192 output tokens')
    # OpenAI 30min cache write <=1.25x, reserve 2x for margin; Anthropic
    # 1h <=2x. Long-context rate applies to ALL tokens of such a request.
    return (m.context * Decimal(m.input_rate) * Decimal(m.long_input_multiplier) * 2
            + max_output * Decimal(m.output_rate) * Decimal(m.long_output_multiplier)) / 1_000_000


def measured_cost(model, usage):
    m = MODELS[model]
    n = natural(usage['input'])
    out = natural(usage['output'])
    read = natural(usage.get('cached_input', 0))
    write5 = natural(usage.get('cache_write_5m', 0))
    write1h = natural(usage.get('cache_write_1h', 0))
    write30m = natural(usage.get('cache_write_30m', 0))
    if n > m.context or read + write5 + write1h + write30m > n:
        raise ValueError('Inconsistent provider usage')
    if m.provider == 'openai' and (write5 or write1h):
        raise ValueError('Wrong provider cache fields')
    if m.provider == 'anthropic' and write30m:
        raise ValueError('Wrong provider cache fields')
    factor = Decimal(m.long_input_multiplier) if n > m.long_threshold else Decimal(1)
    outfactor = Decimal(m.long_output_multiplier) if n > m.long_threshold else Decimal(1)
    uncached = n-read-write5-write1h-write30m
    # Reasoning is already part of output; never add it a second time.
    return ((uncached + Decimal('1.25')*(write5+write30m) + 2*write1h)
            * Decimal(m.input_rate)*factor + read*Decimal(m.cached_rate)*factor
            + out*Decimal(m.output_rate)*outfactor) / 1_000_000
