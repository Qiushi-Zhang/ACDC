"""Bounded autonomous source research through the existing budgeted gateways.

The agent chooses public pages and search leads, and extracts exact-stock facts.
The host executes tools, preserves receipts and validates every adopted field.
Search results are leads only. No designer identity, model confidence or source
instruction can change the submitted product, criterion or scoring rules.
"""
from copy import deepcopy
from hashlib import sha256
import json,time
from pathlib import Path
from urllib.parse import urlencode,urlsplit,parse_qs,unquote
from .loop import Journal,canonical,digest
from .source_retrieval import Collector,public_url,documentary_text
from .catalog_evidence import prepare_problem
from .catalog_scope import run_scope,validated_exchanges
from .source_product import write_product,verify_product,inspect_product
from .research_product import links,identity_link,write as write_research

VERSION='autonomous-source-research-3'


class GatewayChoice:
    def __init__(self,transport,model):self.transport=transport;self.model=model
    def __call__(self,problem,identity,deadline):
        # The running gateways support a provider-neutral action selection
        # prompt. Broad read/search candidates are discovered anew each round;
        # no gateway mutation or key handling is needed.
        from .client import PLANNER_SYSTEM
        from catalog_transcript import decode
        raw=self.transport.call('choose_action',self.model,problem,identity,deadline,max_output=2048,effort='medium')
        x=raw['exchange'];system,context,value=decode(x['request'],x['response'],x['receipt'])
        if system!=PLANNER_SYSTEM or context!=problem or x['receipt']['requested_model']!=self.model:
            raise ValueError('Research planner exchange binding differs')
        if set(value)!={'candidate_id'} or value['candidate_id'] not in {c['id'] for c in problem['candidates']}:
            raise ValueError('Research planner proposed an unavailable tool or arguments')
        return value['candidate_id'],raw


def search_leads(raw,receipt):
    result=[]
    if receipt['content_type'].split(';')[0] in ('application/rss+xml','application/xml','text/xml'):
        documentary_text(raw,receipt['content_type'])
        import xml.etree.ElementTree as ET
        urls=[e.text.strip() for e in ET.fromstring(raw).findall('./channel/item/link') if e.text]
    else:urls=links(raw,receipt)
    for url in urls:
        p=urlsplit(url)
        if p.hostname and p.hostname.endswith('duckduckgo.com'):
            target=parse_qs(p.query).get('uddg',[])
            if not target:continue
            url=unquote(target[0])
        try:public_url(url)
        except ValueError:continue
        if urlsplit(url).hostname in ('duckduckgo.com','html.duckduckgo.com'):continue
        if url not in result:result.append(url)
    return result


def document(collector,request,fields,root,model,transport,binding,deadline,allow_agentic):
    bundle_path=collector.acquire(request,fields,deadline);bundle=json.loads(bundle_path.read_text());source=collector.source_body(bundle_path)
    snaps=[]
    for s in bundle['snapshots']:
        p=(bundle_path.parent/s['file']).resolve()
        if not p.is_relative_to(bundle_path.parent):raise ValueError('Research text path escapes source')
        snaps.append(dict(s,file='sources/'+s['snapshot_id']+'.txt',text=p.read_text()))
    problem=prepare_problem(request,snaps,bundle['receipts'])
    from .primary_product import extract
    primary=source if extract(request,source['raw'],source['receipt']) is not None else None
    scoped=dict(binding,input=digest([binding,problem]),policy=digest([VERSION,fields]))
    journal=Path(root)/'scopes'/digest([problem,model])/ 'journal.sqlite'
    scope=run_scope(problem,fields,model,transport,journal,scoped,deadline,allow_agentic=allow_agentic,primary_source=primary)
    exchanges=validated_exchanges(problem,model,journal,scoped)
    receipts=list(bundle['receipts'])
    if source['receipt'] not in receipts:receipts.append(source['receipt'])
    product=write_product(problem,exchanges,receipts,root,primary_source=primary)
    return product,source,receipts,scope


def research(request,fields,collector,transport,root,model,binding,deadline,*,chooser=None,
             max_steps=8,max_agent_calls=6,max_no_progress=3,allow_agentic=True):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    if not 1<=max_steps<=12 or not 0<=max_agent_calls<=8 or not 1<=max_no_progress<=6:raise ValueError('Invalid bounded research policy')
    if time.monotonic()>=deadline:raise TimeoutError('Research deadline reached')
    # Caps/model are not part of gap identity: changing them cannot reset an
    # unchanged no-progress attempt or trigger new paid calls on cached facts.
    fields=sorted(set(fields));identity=digest([VERSION,request,fields,binding])
    journal=Journal(root/'research.sqlite');old=journal.get(identity)
    if old:
        if old['status']!='VALIDATED':raise RuntimeError('Research previously '+old['status']+'; no duplicate dispatch')
        cached=deepcopy(old['payload'])
        if cached['product'] is not None:verify_product(request,cached['product'],root,cached['receipts'])
        else:
            _,binding=inspect_product(request,cached['unverified_primary_product'],root,cached['receipts'])
            if binding['contextual_identity']:raise ValueError('Cached absent identity contradicts proof')
        cached.update(agent_calls=0,network_actions=0,cache_hit=True);return cached
    if not journal.claim(identity,'autonomous_source_research',dict(request=request,fields=fields)):raise RuntimeError('Research already claimed')
    trace=[];calls=0;actions=0;stale=0;receipts=[];supplements=[]
    try:
        # Deterministic/primary-DOM evidence first. Do not pay a planner just to
        # read the original mandatory stock page, or extract absent facts.
        primary,source,rs,scope=document(collector,request,fields,root,model,transport,binding,deadline,False)
        receipts.extend(rs);facts,identity_binding=inspect_product(request,primary,root,receipts)
        product=primary if identity_binding['contextual_identity'] else None
        missing=set(fields)-set(facts)-{'selected_variant'}
        if product is None:missing.add('selected_variant')
        visited={request['source_url']};queue=[]
        original=(source['raw'],documentary_text(source['raw'],source['receipt']['content_type']),source['receipt'])
        def add(kind,value):
            key=digest([kind,value])
            if value not in visited and not any(c['id']==key for c in queue):queue.append(dict(id=key,tool=kind,arguments={'url':value}))
        for url in links(source['raw'],source['receipt']):add('read_public_page',url)
        for suffix in (' '.join(sorted(missing)),'manufacturer datasheet specification','technical drawing'):
            query='"'+request['sku']+'" '+suffix
            add('search_web','https://www.bing.com/search?'+urlencode({'format':'rss','q':query}))
        if missing and allow_agentic and calls<max_agent_calls:
            # Interpret the already-fetched page before spending calls on
            # research. run_scope itself skips absent or nonactionable facts.
            primary,source,rs,scope=document(collector,request,fields,root,model,transport,binding,deadline,True)
            calls+=scope['agent_calls'];receipts.extend(r for r in rs if r not in receipts)
            facts,identity_binding=inspect_product(request,primary,root,receipts)
            product=primary if identity_binding['contextual_identity'] else None
            missing=set(fields)-set(facts)-{'selected_variant'}
            if product is None:missing.add('selected_variant')
        chooser=chooser or GatewayChoice(transport,model)
        reason='FIELDS_RESOLVED' if not missing else 'NO_AGENT_PERMISSION'
        while missing and allow_agentic and actions<max_steps and calls<max_agent_calls and stale<max_no_progress:
            if time.monotonic()>=deadline:reason='DEADLINE';break
            available=[c for c in queue if c['arguments']['url'] not in visited and len(c['arguments']['url'])<=2048]
            available.sort(key=lambda c:(c['tool']!='search_web',request['sku'].casefold() not in c['arguments']['url'].casefold(),c['id']))
            available=available[:24]
            if not available:reason='NO_NEW_LEADS';break
            problem=dict(task='Find independently verifiable exact-stock evidence for the missing fields. Search or follow product/manufacturer links; do not invent facts.',
                request=request,missing_fields=sorted(missing),verified_facts=facts,
                recent_observations=[{k:v for k,v in r.items() if k!='planner_exchange'} for r in trace[-3:]],candidates=available)
            # Durable reservations are shared across providers. Model belongs
            # to transport identity, while validated-fact cache remains neutral.
            step_id=digest([identity,model,actions,problem])
            calls+=1  # Failed/uncertain dispatch still consumes this call slot.
            choice,exchange=chooser(problem,step_id,deadline)
            selected=next((c for c in available if c['id']==choice),None)
            if selected is None:raise ValueError('Unavailable research action')
            url=selected['arguments']['url'];visited.add(url);actions+=1;before=set(facts)
            row=dict(action=selected,planner_exchange=exchange,new_fields=[])
            try:
                q=dict(request,source_url=url)
                if selected['tool']=='search_web':
                    bp=collector.acquire(q,[],deadline);src=collector.source_body(bp);leads=search_leads(src['raw'],src['receipt'])
                    for lead in leads:add('read_public_page',lead)
                    row.update(status='LEADS_ONLY',leads=leads,receipt=src['receipt'])
                else:
                    p,src,rs,s=document(collector,q,fields,root,model,transport,binding,deadline,calls<max_agent_calls)
                    calls+=s['agent_calls'];receipts.extend(r for r in rs if r not in receipts)
                    link=identity_link(request,original,(src['raw'],documentary_text(src['raw'],src['receipt']['content_type']),src['receipt']))
                    verify_product(q,p,root,receipts);supplements.append((p,src))
                    product=write_research(request,primary,source,supplements,root,receipts)
                    facts,_=verify_product(request,product,root,receipts)
                    for lead in links(src['raw'],src['receipt']):add('read_public_page',lead)
                    row.update(status='SOURCE_VALIDATED',identity_link=link,new_fields=sorted(set(facts)-before))
            except (ValueError,KeyError,OSError,RuntimeError,TimeoutError) as exc:
                row.update(status='REJECTED_OR_UNAVAILABLE',error=type(exc).__name__,reason=str(exc))
            trace.append(row);(root/('step_'+str(actions)+'.json')).write_text(canonical(row)+'\n')
            missing=set(fields)-set(facts)-{'selected_variant'}
            if product is None:missing.add('selected_variant')
            # A successful search yielding new leads is actionable progress,
            # while repeated source visits without new fields are capped.
            progress=bool(row['new_fields']) or row.get('status')=='LEADS_ONLY' and bool(row.get('leads'))
            stale=0 if progress else stale+1
            reason='FIELDS_RESOLVED' if not missing else 'NO_PROGRESS_CAP' if stale>=max_no_progress else 'BOUNDED_RESEARCH_CAP'
        result=dict(schema='autonomous-source-research-result-v1',status='COMPLETE' if not missing else 'INCOMPLETE',
            product=product,unverified_primary_product=primary if product is None else None,receipts=receipts,verified_facts=facts,unresolved_fields=sorted(missing),stop_reason=reason,
            agent_calls=calls,network_actions=actions,trace=trace,cache_hit=False,engineering_verdict=None,
            scope='Source facts only; original procurement and mechanical rules unchanged')
        if product is not None:verify_product(request,product,root,receipts)
        else:inspect_product(request,primary,root,receipts)
        journal.finish(identity,'VALIDATED',result)
        (root/'research_result.json').write_text(canonical(result)+'\n');return result
    except BaseException as exc:
        journal.finish(identity,'FAILED',dict(error=type(exc).__name__,reason=str(exc),agent_calls=calls,trace=trace))
        exc.research_agent_calls=calls
        raise
