"""Replay the bounded catalog transport transcript, without changing its facts.

The legacy consumer expected explicit request-key/equivalence fields. The
controller instead saved the exact request and a contextual identity assertion.
This adapter requires that original exchange and exact proposal reconstruction.
Source receipts and byte/quote validation remain the consumer's responsibility.
"""
import hashlib
import json
from pathlib import Path

# Exact audited extractor instruction: identity includes size/material/pack;
# missing measurements may not be inferred. Other prompt versions need review.
PROMPT_SHA256 = '8ba588faeba6ff556a62f3ab1dfc21bd68786993e443b05081d2ce2bf4cae0ac'


def _load(path):
    from catalog_transcript import parse
    return parse(path.read_text())


def matches_context(request, proposal, root, _conflicts=None):
    root = Path(root).resolve()
    matches = []
    try:
        for call in sorted(root.glob('call_[0-9][0-9][0-9]')):
            if not call.resolve().is_relative_to(root):
                return False
            if any(not (call / n).resolve().is_relative_to(root) for n in ('request.json', 'response.json')):
                return False
            sent = _load(call / 'request.json')
            result = _load(call / 'response.json')
            receipt_path = call / 'receipt.json'
            if receipt_path.exists() and not receipt_path.resolve().is_relative_to(root):
                return False
            receipt = _load(receipt_path) if receipt_path.exists() else None
            from catalog_transcript import decode
            system, context, parsed = decode(sent, result, receipt)
            if context.get('request') != request:
                continue
            matches.append((system, context, parsed))
        if len(matches) != 1:
            return False
        system, context, parsed = matches[0]
        if hashlib.sha256(system.encode()).hexdigest() != PROMPT_SHA256:
            return False
        if parsed.get('identity_verified') is not True or not isinstance(parsed.get('selected_variant'), str) or not parsed['selected_variant'].strip():
            return False
        rebuilt = dict(item_id=request['item_id'], source_url=request['source_url'], sku=request['sku'],
                       selected_variant=parsed['selected_variant'], identity_verified=True,
                       dimensions_mm={}, evidence=[], notes=parsed['notes'])
        values = {}
        for fact in parsed['facts']:
            snapshots = [s for s in context['snapshots'] if s['snapshot_id'] == fact['snapshot_id']]
            if len(snapshots) != 1:
                continue
            snap = snapshots[0]
            path = (root / snap['file']).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                return False
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != snap['snapshot_id'] or snap.get('source_url') != request['source_url']:
                return False
            # The assertion must actually have seen the source text it cites.
            if snap.get('text') != raw.decode()[:120000]:
                return False
            quote = fact['quote']
            if not quote or quote not in raw.decode():
                continue
            field, value = fact['dimension'], fact['value']
            if field in values and values[field] != value:
                if _conflicts is None or field in ('selected_variant','material'):
                    return False
                _conflicts.add(field)  # Consumer must discard all conflicting values.
            values[field] = value
            rebuilt['evidence'].append(dict(dimension=field, quote=quote, file=snap['file'],
                                            sha256=snap['snapshot_id'], url=request['source_url']))
            if field in ('unit_mass_g', 'bearing_type', 'material'):
                rebuilt[field] = value
            elif field != 'selected_variant':
                rebuilt['dimensions_mm'][field] = value
        return 'selected_variant' in values and rebuilt == proposal
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False

def qualified_context(request,proposal,root):
    """Exact original exchange with conflicting numerical fields quarantined.

    This does not select either value and cannot fix false product identity.
    The producer's complete last-write serialization must still match exactly.
    """
    conflicts=set()
    return matches_context(request,proposal,root,_conflicts=conflicts),conflicts
