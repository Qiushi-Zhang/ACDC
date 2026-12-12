"""Replayable primary-product DOM context for explicit selected-stock facts.

This proof family separates HTML ownership from field parsing. Exact selected
ASIN controls, final URL and each primary block's stock-owned ancestor must
agree. Canonical SEO links do not bind a selected variant. Recommendations,
hidden prose, unowned descriptions and other stock subtrees are excluded.
No subtype, size order, weight, availability or material is inferred.
"""
import codecs,re
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import urlsplit
from .fact_grounding import MATERIALS,BEARINGS

VERSION='primary-product-dom-1'
VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
IGNORE={'script','style','template','svg','canvas','noscript'}


class DOM(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.nodes=[dict(tag='document',attrs={},parent=None,children=[])];self.stack=[0]
    def handle_starttag(self,tag,attrs):
        if len(self.nodes)>=200000 or len(self.stack)>256:raise ValueError('DOM structural bound exceeded')
        ambiguous=len(dict(attrs))!=len(attrs)
        i=len(self.nodes);self.nodes.append(dict(tag=tag,attrs=dict(attrs),parent=self.stack[-1],children=[],ambiguous_attributes=ambiguous));self.nodes[self.stack[-1]]['children'].append(i)
        if tag not in VOID:self.stack.append(i)
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.stack.pop()
    def handle_endtag(self,tag):
        for k in range(len(self.stack)-1,0,-1):
            if self.nodes[self.stack[k]]['tag']==tag:self.stack=self.stack[:k];return
    def handle_data(self,data):self.nodes[self.stack[-1]]['children'].append(data)
    def ancestors(self,i):
        while i is not None:yield i;i=self.nodes[i]['parent']
    def descendants(self,i):
        for c in self.nodes[i]['children']:
            if isinstance(c,int):yield c;yield from self.descendants(c)
    def hidden(self,i):
        for k in self.ancestors(i):
            n=self.nodes[k];a=n['attrs']
            if n['tag'] in IGNORE or 'hidden' in a or a.get('aria-hidden','').lower()=='true' or re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)',a.get('style',''),re.I):return True
        return False
    def text(self,i):
        if self.hidden(i):return ''
        parts=[]
        for c in self.nodes[i]['children']:parts.append(self.text(c) if isinstance(c,int) else c)
        return re.sub(r'\s+',' ',' '.join(parts)).strip()


def asin(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.hostname not in ('amazon.com','www.amazon.com') or p.username or p.password or p.port not in (None,443) or p.fragment:return None
    matches=re.findall(r'/(?:dp|gp/product)/([A-Z0-9]{10})(?=/|$)',p.path)
    return matches[0] if len(matches)==1 else None


def extract(request,raw,receipt):
    """Independently rebuild all facts from original transport bytes and DOM.

    Absence/unsupported markup returns no primary proof. Conflicting selected
    stock ownership rejects; a caller may retain earlier text-only evidence.
    """
    from .mcmaster_product import stock,extract as extract_mcmaster
    if stock(request.get('source_url','')) is not None:return extract_mcmaster(request,raw,receipt)
    sku=request.get('sku');url=request.get('source_url')
    if asin(url)!=sku:return None
    if receipt.get('status')!='FETCHED' or receipt.get('http_status')!=200 or receipt.get('source_url')!=url or receipt.get('body_sha256')!=sha256(raw).hexdigest():raise ValueError('Independent raw-body retrieval binding missing')
    if asin(receipt.get('final_url',''))!=sku:raise ValueError('Final product URL selects a different stock item')
    media=receipt.get('content_type','');encoding=re.search(r'charset\s*=\s*["\']?([\w-]+)',media,re.I)
    if media.split(';')[0].strip().lower() not in ('text/html','application/xhtml+xml'):return None
    if len(raw)>8000000:raise ValueError('Raw product body exceeds bound')
    enc=encoding.group(1) if encoding else 'utf-8';codecs.lookup(enc);doc=DOM();doc.feed(raw.decode(enc,errors='strict'));doc.close()
    def selected(identity):return [(i,n) for i,n in enumerate(doc.nodes) if n['tag']=='input' and n['attrs'].get('id')==identity]
    identities=[]
    for identity in ('ASIN','twister-plus-asin'):
        nodes=selected(identity)
        if not nodes:return None
        if len(nodes)!=1 or nodes[0][1]['attrs'].get('value')!=sku:raise ValueError('Conflicting or duplicate selected ASIN control')
        i,n=nodes[0]
        if any(doc.nodes[k].get('ambiguous_attributes') for k in doc.ancestors(i)):raise ValueError('Ambiguous selected ASIN attributes')
        owners={doc.nodes[k]['attrs'].get('data-csa-c-asin') for k in doc.ancestors(i)}-{None,''}
        if owners!={sku}:raise ValueError('Selected ASIN control lacks exact DOM ownership')
        identities.append(dict(node=i,attribute='value',value=sku,control=identity))
    def owned(i):
        chain=list(doc.ancestors(i));ids={doc.nodes[k]['attrs'].get('id') for k in chain}
        if not {'ppd','centerCol'}.issubset(ids) or any(doc.nodes[k].get('ambiguous_attributes') for k in chain):return False
        owners=set()
        for k in chain:
            a=doc.nodes[k]['attrs']
            for label in ('data-csa-c-asin','data-asin'):
                if a.get(label):owners.add(a[label])
        if owners!={sku}:return False
        # Never strip an unrelated descendant and silently join its surrounding
        # prose; reject that whole primary block instead.
        for k in doc.descendants(i):
            a=doc.nodes[k]['attrs']
            if doc.nodes[k].get('ambiguous_attributes'):return False
            if any(a.get(label) not in (None,'',sku) for label in ('data-csa-c-asin','data-asin')):return False
        return not doc.hidden(i)
    roots=[]
    for tag,identity in (('span','productTitle'),('div','feature-bullets'),('div','productOverview_feature_div')):
        found=[i for i,n in enumerate(doc.nodes) if n['tag']==tag and n['attrs'].get('id')==identity and not doc.hidden(i)]
        if len(found)>1:raise ValueError('Duplicate visible primary product block')
        if found and owned(found[0]):roots.append((identity,found[0]))
    if not any(name=='productTitle' for name,i in roots):return None
    kind=request.get('declared_selection',{}).get('kind');facts=[];blocks=[]
    def add(field,value,quote,node,parser):facts.append(dict(dimension=field,value=value,quote=quote,node=node,parser=parser))
    add('selected_variant',None,sku,identities[0]['node'],'exact-selected-ASIN-controls')
    uncertain=lambda text:bool(re.search(r'\b(?:not|no|without|except|unverified|unknown|may|maybe|might|approximately|approx|about)\b',text,re.I))
    unit=r'(mm|millimet(?:er|re)s?|inches|inch|in\.)'
    labels={'bore':r'(?:bore|inside diameter|inner diameter|i\.d\.)','od':r'(?:outside diameter|outer diameter|o\.d\.)','width':r'width'}
    if kind=='bearing':labels['width']=r'(?:width|thickness)'
    for identity,root in roots:
        if identity=='productOverview_feature_div':
            for i in doc.descendants(root):
                if doc.nodes[i]['tag']!='tr' or doc.hidden(i):continue
                cells=[c for c in doc.nodes[i]['children'] if isinstance(c,int) and doc.nodes[c]['tag'] in ('th','td') and not doc.hidden(c)]
                if len(cells)!=2:continue
                label,value=[doc.text(c) for c in cells];quote=label+' | '+value
                blocks.append(dict(root=identity,node=i,kind='table-row',label=label,value=value,text=quote))
                if uncertain(quote):continue
                if label.lower()=='material':
                    found={k for k,p in MATERIALS.items() if re.search(p,value,re.I)}
                    if len(found)==1:add('material',next(iter(found)),quote,i,'explicit-primary-material-cell')
                field=next((f for f,p in labels.items() if re.fullmatch(p,label,re.I)),None)
                if kind=='bearing' and label.lower()=='item thickness':field='width'
                m=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*'+unit+r'\s*',value,re.I)
                if field and m:
                    v=float(m.group(1))*(25.4 if m.group(2).lower().startswith('in') else 1.)
                    if v>0:add(field,v,quote,i,'explicit-primary-dimension-cell')
        else:
            nodes=([root] if identity=='productTitle' else [i for i in doc.descendants(root) if doc.nodes[i]['tag']=='li' and not any(doc.nodes[k]['tag']=='li' for k in list(doc.ancestors(i))[1:] if k!=root)])
            for i in nodes:
                quote=doc.text(i)
                if not quote:continue
                blocks.append(dict(root=identity,node=i,kind='text',text=quote))
                if uncertain(quote):continue
                for field,label in labels.items():
                    for m in re.finditer(r'(?<![\w-])'+label+r'\s*[:=]\s*(\d+(?:\.\d+)?)\s*'+unit+r'(?!\w)',quote,re.I):
                        v=float(m.group(1))*(25.4 if m.group(2).lower().startswith('in') else 1.)
                        if v>0:add(field,v,quote,i,'explicit-primary-labeled-dimension')
                if kind=='bearing':
                    types={k for k,p in BEARINGS.items() if re.search(p,quote,re.I)}
                    if len(types)==1:add('bearing_type',next(iter(types)),quote,i,'explicit-primary-construction')
    canonical=[n['attrs'].get('href') for n in doc.nodes if n['tag']=='link' and n['attrs'].get('rel')=='canonical']
    return dict(schema=VERSION,source_url=url,sku=sku,raw_body_sha256=sha256(raw).hexdigest(),selected_identity_controls=identities,primary_blocks=blocks,facts=facts,
        canonical_urls_not_used_for_variant_binding=canonical,missing_facts_not_inferred=True)
