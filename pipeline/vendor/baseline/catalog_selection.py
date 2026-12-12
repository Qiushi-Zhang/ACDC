"""Exact selection or source-backed, request-bound wording equivalence."""
import re

def selection_key(value):
    if not isinstance(value, str):
        return None
    return re.sub(r'\s*\(\s*[1-9]\d*\s+units?\s+of\s+the\s+pack\s*\)\s*$', '', value).strip()

def same_selection(requested, selected):
    a, b = selection_key(requested), selection_key(selected)
    return a is not None and b is not None and a == b


def matches_product(product, response):
    """Accept textual equality or an explicitly bound, quoted extraction equivalence.

    The extractor may translate supplier wording (M3x6 vs M3-0.5 x 6mm).
    It must not discard size/material/pack differences. Callers still validate
    the evidence bytes, URL, hash and quote before using any numeric fact.
    """
    if not product.get('variant') or same_selection(product['variant'],response.get('selected_variant')):
        return True
    try:
        from .catalog_requests import response_matches
    except ImportError:
        from catalog_transport.catalog_requests import response_matches
    return (response_matches(product,response) and response.get('selection_matches_request') is True
            and isinstance(response.get('selected_variant'),str) and bool(response['selected_variant'].strip())
            and isinstance(response.get('selection_explanation'),str) and bool(response['selection_explanation'].strip())
            and any(e.get('dimension')=='selected_variant' and e.get('quote') for e in response.get('evidence',[])))
