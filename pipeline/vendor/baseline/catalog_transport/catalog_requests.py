"""Bind extraction responses and caches to requests, never merely to a URL.

Binding proves which question was answered; it is not product/source evidence.
An unavailable selection is a valid response with selected_variant=None.
"""
import hashlib
import json


def product_key(product):
    return json.dumps({k: product.get(k, '') for k in
                       ('source_url', 'sku', 'variant')}, sort_keys=True)


def request_key(product):
    return hashlib.sha256(product_key(product).encode()).hexdigest()


def extraction_request(product):
    return dict(product, request_key=request_key(product))


def response_matches(product, response):
    return (isinstance(response, dict)
            and response.get('request_key') == request_key(product)
            and response.get('source_url') == product.get('source_url')
            and response.get('sku') == product.get('sku')
            and 'requested_variant' in response
            and response['requested_variant'] == product.get('variant', ''))


def bind_responses(products, responses):
    """Require exactly one bound response per request, including blocked ones."""
    expected = {request_key(p): p for p in products}
    if len(expected) != len(products) or not isinstance(responses, list):
        raise ValueError('Catalog request coverage is ambiguous')
    bound = {}
    for response in responses:
        key = response.get('request_key') if isinstance(response, dict) else None
        if not isinstance(key, str) or key not in expected or key in bound:
            raise ValueError('Catalog response has an unknown or duplicate request key')
        product = expected[key]
        if not response_matches(product, response):
            raise ValueError('Catalog response URL, SKU or requested variant does not match its request')
        bound[key] = response
    if set(bound) != set(expected):
        raise ValueError('Catalog interpreter request coverage mismatch')
    return {product_key(expected[key]): response for key, response in bound.items()}
