"""Bounded public supplier snapshots and positive-only catalog evidence caching.

Retrieval is not product verification. The existing interpreter and procurement
checks still establish selection, dimensions and CAD correspondence. No cookies,
credentials, proxy rotation or challenge solving are used.
"""
import hashlib
import json
import time
from pathlib import Path

from .catalog_requests import response_matches
from .catalog_selection import matches_product
from .research import Research

VERSION = 'supplier-retrieval-v1'
DOMAINS = ('amazon.com', 'www.amazon.com', 'mcmaster.com', 'www.mcmaster.com')
MAX_SECONDS = 90


def reusable_evidence(product, item, workspace):
    """A bound blocked/empty response is a result, never a positive cache hit."""
    if not response_matches(product, item) or item.get('identity_verified') is not True:
        return False
    if not isinstance(item.get('selected_variant'), str):
        return False
    if not matches_product(product,item):
        return False
    evidence = item.get('evidence')
    if not isinstance(evidence, list) or not evidence:
        return False
    workspace = Path(workspace).resolve()
    dimensions = set()
    for ev in evidence:
        if not isinstance(ev, dict) or not isinstance(ev.get('file'), str):
            return False
        file = (workspace / ev['file'].removeprefix('/workspace/')).resolve()
        if not file.is_relative_to(workspace) or not file.is_file():
            return False
        raw = file.read_bytes()
        quote = ev.get('quote')
        if (hashlib.sha256(raw).hexdigest() != ev.get('sha256')
                or not isinstance(quote, str) or not quote.strip()
                or quote not in raw.decode('utf-8', errors='replace')
                or ev.get('url') != product['source_url']):
            return False
        dimensions.add(ev.get('dimension'))
    return 'selected_variant' in dimensions if product.get('variant') else True


def prepare_snapshots(products, extraction, deadline, cancel, tick=lambda: None,
                      research_factory=Research):
    """One ordinary HTTPS GET per distinct URL, within the evaluator's deadline.

    Full responses/receipts are preserved. A 200 response can still be a challenge
    or an application shell: only the interpreter may establish useful evidence.
    Failures are passed to the native-web fallback, not converted to false facts.
    """
    folder = Path(extraction) / 'inputs' / 'supplier_snapshots'
    folder.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    stop = min(deadline, began + MAX_SECONDS)
    research = research_factory(folder, DOMAINS, stop, cancel)
    records = []
    for url in dict.fromkeys(p['source_url'] for p in products):
        tick()
        if cancel.is_set():
            raise RuntimeError('Catalog retrieval cancelled')
        if time.monotonic() >= stop:
            records.append(dict(url=url, status='NOT_FETCHED', reason='Bounded retrieval time exhausted; native-web fallback available'))
            continue
        result = research.call(dict(action='open', url=url))
        if 'error' in result:
            records.append(dict(url=url, status='RETRIEVAL_ERROR', reason=result['error']))
            continue
        record = {k: result[k] for k in ('url', 'final_url', 'retrieved_utc', 'sha256', 'mime')}
        for key in ('path', 'text_path'):
            if key in result:
                record[key] = '/inputs/supplier_snapshots/' + result[key].removeprefix('/workspace/')
        if 'text_path' in result:
            text_file = folder / result['text_path'].removeprefix('/workspace/')
            record['text_sha256'] = hashlib.sha256(text_file.read_bytes()).hexdigest()
        record.update(status='FETCHED_UNVERIFIED', note='HTTP retrieval success does not establish exact product or selected variant')
        records.append(record)
    manifest = dict(version=VERSION, elapsed_seconds=time.monotonic()-began,
                    max_seconds=MAX_SECONDS, records=records)
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    tick()
    return manifest


EXTRACTION_INSTRUCTIONS = '''
SUPPLIER RETRIEVAL UPDATE (route only; engineering evidence rules unchanged):
First inspect /inputs/supplier_snapshots/manifest.json. The controller has made
ordinary public HTTPS GET requests to the submitted supplier URLs and preserved
the actual response files, text and retrieval receipts. Use these independently
retrieved pages BEFORE native-web retrieval. This supersedes the native-web-only
retrieval sentence above. No credentials or challenge solving are permitted.
FETCHED_UNVERIFIED means downloaded, not product-verified: reject captcha/login,
application-shell and unrelated/other-variant content as product evidence.
For useful snapshots, copy the COMPLETE text file unchanged to /workspace/sources,
preserve its receipt, and cite exact quotes and that copied file's SHA256. Use
the requested supplier URL for evidence.url; record final URL in source metadata.
Do not use a related/recommended product or another size shown on the same page.
If the snapshot is blocked, empty, a shell, or lacks necessary evidence, use the
normal native-web tools for the same exact product as the bounded fallback.
Do not infer absent dimensions, substitute products, or treat requests as facts.
Keep every bound response, including failures. Add retrieval_status as one of:
verified_source, retrieval_blocked, product_not_verified, incomplete_source.
State the exact cause and missing fields; retrieval failure is not unavailability.
'''
