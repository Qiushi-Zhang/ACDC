"""Compare supported catalog classifications without inferring a subtype.

This relation concerns source descriptions only. It grants no mechanical support
or strength and does not alter the nominal bearing models.
"""
from bearing_contract import TYPES


def compare(required, sourced):
    if required not in TYPES or sourced not in TYPES:
        return 'UNRESOLVED'
    if required == sourced:
        return 'YES'
    # A broad radial classification does not establish the row/groove subtype.
    if sourced == 'radial':
        return 'UNRESOLVED'
    if required == 'radial':
        return 'YES' if sourced == 'single_row_deep_groove' else 'UNRESOLVED'
    return 'NO'
