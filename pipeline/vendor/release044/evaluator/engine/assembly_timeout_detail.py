"""Bind diagnostic worker progress to the operation that actually failed.

This metadata never supplies geometry acceptance or changes a verdict. A stale,
truncated or mismatched worker marker is explicitly excluded from attribution.
"""
import json
from pathlib import Path

def capture(output, operation, before, budget):
    if budget <= 0:
        return dict(state='NOT_STARTED_BUDGET_EXHAUSTED', active_pair=None)
    path = Path(output) / 'assembly_pairs205' / 'active_pair.json'
    try:
        if path.stat().st_size > 65536:
            raise ValueError('Oversized diagnostic marker')
        row = json.loads(path.read_text())
        if not isinstance(row, dict):
            raise ValueError('Invalid diagnostic marker')
        valid = (row.get('operation') == operation['id']
            and row.get('member') in operation['instances']
            and row.get('obstacle') in before
            and row.get('obstacle') not in operation['instances']
            and row.get('path') == operation['translation_path'])
        if not valid:
            return dict(state='STALE_OR_UNBOUND_MARKER', active_pair=None)
        return dict(state='BOUND_ACTIVE_PAIR', active_pair={k: row[k]
            for k in ('operation', 'member', 'obstacle', 'path')},
            scope='Last started query, not a collision or successful-motion result')
    except (OSError, ValueError, TypeError) as exc:
        return dict(state='DIAGNOSTIC_MARKER_UNAVAILABLE', active_pair=None,
            diagnostic_error_type=type(exc).__name__)
