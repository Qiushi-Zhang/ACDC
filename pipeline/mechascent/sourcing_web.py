"""Hosted public-web evidence, with semantic authority retained by the agent.

No supplier allowlist, product parser or claim validator. The host reports URLs
consulted by its tool; those records are provenance, not proof of product match.
"""
from .files import digest, write


def enable(body, maximum=8):
    body['tools'].append(dict(type='web_search', external_web_access=True))
    body['max_tool_calls'] = maximum
    body['include'] = list(dict.fromkeys(body.get('include', []) + ['web_search_call.action.sources']))
    return body


def ingest(reader, response):
    """Bind cited URLs only to native provider tool output, not model arguments."""
    from .release import imports
    imports()
    from supervisor.source_retrieval import public_url
    receipts = []
    for item in response.get('native', []):
        if item.get('type') != 'web_search_call' or item.get('status') != 'completed':
            continue
        action = item.get('action')
        if not isinstance(action, dict):
            continue # Missing metadata cannot establish URL provenance.
        urls = []
        if action.get('type') in ('open_page', 'find_in_page') and action.get('url'):
            urls.append(action['url'])
        urls += [s['url'] for s in action.get('sources', []) if s.get('url')]
        for url in dict.fromkeys(urls):
            public_url(url)
            # Native source IDs are complete URLs; keep every tool receipt immutable.
            entry = dict(source_url=url, status='FETCHED', representation='provider_web_tool_reference',
                         warning='Tool consulted this URL. No raw page snapshot or product verdict implied.',
                         provider_response_id=response.get('id'), provider_item=item,
                         provider_response_sha256=digest(response))
            key = url
            if key not in reader.records:
                reader.records[key] = entry
                # Reader.integrity uses keys as filenames; URLs need separate storage.
                receipts.append(dict(source_id=key, path=digest(key)+'.json', record=entry))
            else:
                continue
    return receipts


def persist(reader, receipts):
    for entry in receipts:
        write(reader.root/('web_'+entry['path']), entry['record'])


def integrity(reader):
    import json
    from hashlib import sha256
    for key, row in reader.records.items():
        name = 'web_'+digest(key)+'.json' if key.startswith('https://') else key+'.json'
        if json.loads((reader.root/name).read_text()) != row:
            raise RuntimeError('Source receipt changed after retrieval')


def reader(root, deadline):
    from .source_reader import Reader
    class WebReader(Reader):
        def integrity(self):
            integrity(self)
        def accept(self, response):
            entries = ingest(self, response)
            persist(self, entries)
            self.integrity()
            return [r['source_id'] for r in entries]
    return WebReader(root, deadline)
