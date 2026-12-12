"""Sourcing-only transport experiment: exact text, on-demand links, grouped judgments."""
import copy, hashlib, json
from mechascent.sourcing_web import reader as original_reader

PAGE_KEYS = ('source_id','source_url','final_url','status','http_status','fetched_at','text_sha256','representation','reason','text','start','total_characters','warning')
def compact_page(reply):
    out={k:reply[k] for k in PAGE_KEYS if k in reply}
    out['link_count']=len(reply.get('links',[]))
    out['links_access']='Use source_links to inspect links; full metadata/snapshot preserved outside model context.'
    return out

def reader(root,deadline):
    inner=original_reader(root,deadline)
    class Compact:
        def __getattr__(self,name):return getattr(inner,name)
        def page(self,url,start,limit):return compact_page(inner.page(url,start,limit))
        def links(self,url,start,limit):
            page=inner.page(url,0,1);key=page['source_id'];rows=inner.records[key].get('links',[])
            return dict(source_id=key,start=start,total_links=len(rows),links=rows[start:start+limit])
        def find(self,url,query,start):
            page=inner.page(url,0,1);text=inner.records[page['source_id']].get('text','')
            at=text.casefold().find(query.casefold(),start)
            begin=max(0,at-400) if at>=0 else 0
            return dict(source_id=page['source_id'],match_at=at,start=begin,total_characters=len(text),text=text[begin:at+len(query)+1200] if at>=0 else '',note='Literal text search only; no product judgment. Use read_source for any other range.')
    return Compact()

def compact_packet(packet):
    # Exact profiles and IDs retained. Provenance hashes remain in host packet,
    # not repeatedly tokenized; duplicated population list is unnecessary.
    out=copy.deepcopy(packet)
    out.pop('units');out.pop('input_hashes')
    return out

def expand_groups(groups,population):
    rows=[]
    for g in groups:
        if not g['units']:raise ValueError('Empty judgment group')
        rows.extend(dict(unit=u,outcome=g['outcome'],reason=g['reason'],evidence_ids=g['evidence_ids']) for u in g['units'])
    ids=[r['unit'] for r in rows];expected=[u['id'] for u in population]
    if len(ids)!=len(set(ids)) or set(ids)!=set(expected):raise ValueError('Every original unit exactly once; no overlaps/omissions')
    return rows

def tools():
    from mechascent.sourcing_session import base_tools
    from mechascent.harness_protocol import obj,TEXT
    specs=[t for t in base_tools() if t['name']!='submit_sourcing_result']
    # Same full-text capability, wider page to avoid needless second roundtrips.
    specs[0]['parameters']['properties']['limit']['maximum']=20000
    specs += [dict(name='source_links',description='Inspect links separately, only if needed. Complete list paged; original URLs preserved.',parameters=obj(url=TEXT,start=dict(type='integer',minimum=0),limit=dict(type='integer',minimum=1,maximum=20))),
      dict(name='find_source',description='Find exact text in a retrieved public page, returns original excerpt and offsets. No field extraction or semantic filtering.',parameters=obj(url=TEXT,query=dict(type='string',minLength=1),start=dict(type='integer',minimum=0))),
      dict(name='submit_sourcing_groups',description='Final sourcing decisions. Group units sharing a judgment; all required unit IDs exactly once, with reasons and fetched evidence. Host expands groups and performs only accounting.',parameters=obj(groups=dict(type='array',minItems=1,items=obj(units=dict(type='array',minItems=1,items=TEXT),outcome=dict(type='string',enum=['MATCH','MISMATCH','UNVERIFIED']),reason=TEXT,evidence_ids=dict(type='array',items=TEXT)))))]
    return specs
