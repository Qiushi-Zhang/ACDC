"""Exact-stock multi-document evidence; research never changes a submission.

Supplemental sources require a documentary link from the submitted product
page on the same origin, or an exact backlink identifying that submitted URL.
The source's facts independently identify the same stock and are replayed by
the existing validator. A search snippet or a model's confidence is not proof.
"""
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import json,re
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from .loop import canonical,digest
from .source_retrieval import public_url,documentary_text

PROTOCOL='validated-researched-source-facts-v1'


class Links(HTMLParser):
    def __init__(self,base):super().__init__(convert_charrefs=True);self.base=base;self.links=[];self.hidden=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag in ('script','style','template') or 'hidden' in d or d.get('aria-hidden')=='true':self.hidden.append(tag)
        if self.hidden or tag!='a' or not d.get('href'):return
        url=urljoin(self.base,d['href']).split('#')[0]
        try:public_url(url)
        except ValueError:return
        if url not in self.links:self.links.append(url)
    def handle_endtag(self,tag):
        if tag in self.hidden:self.hidden.remove(tag)


def links(raw,receipt):
    if receipt['content_type'].split(';')[0] not in ('text/html','application/xhtml+xml'):return []
    parser=Links(receipt['final_url']);parser.feed(raw.decode('utf-8',errors='replace'));return parser.links


def validate_document(doc,root,receipts):
    root=Path(root).resolve();p=(root/doc['file']).resolve()
    if not p.is_relative_to(root):raise ValueError('Research document escapes evidence root')
    raw=p.read_bytes();receipt=doc['receipt']
    if receipt not in receipts or receipt.get('status')!='FETCHED' or receipt.get('http_status')!=200:
        raise ValueError('Independent research receipt missing')
    public_url(receipt['source_url']);public_url(receipt['final_url'])
    if sha256(raw).hexdigest()!=receipt['body_sha256']:raise ValueError('Research body changed')
    text=documentary_text(raw,receipt['content_type'])
    if sha256(text.encode()).hexdigest()!=receipt['full_text_sha256']:raise ValueError('Research text changed')
    return raw,text,receipt


def identity_link(request,primary,secondary):
    raw,_,receipt=primary;_,text,other=secondary
    if receipt['source_url']!=request['source_url']:raise ValueError('Original product source differs')
    a=urlsplit(receipt['final_url']);b=urlsplit(other['source_url'])
    same_origin=(a.scheme,a.netloc)==(b.scheme,b.netloc)
    if same_origin and other['source_url'] in links(raw,receipt):return 'ORIGINAL_PRODUCT_SAME_ORIGIN_LINK'
    token=re.compile(r'(?<![\w-])'+re.escape(request['sku'])+r'(?![\w-])',re.I)
    if same_origin and (a.scheme,a.netloc)==(urlsplit(request['source_url']).scheme,urlsplit(request['source_url']).netloc) and token.search(text):
        return 'SAME_SUPPLIER_EXACT_STOCK_DOCUMENT'
    for paragraph in re.split(r'\n\s*\n',text):
        if request['source_url'] in paragraph and token.search(paragraph):return 'EXACT_STOCK_ORIGINAL_PRODUCT_BACKLINK'
    raise ValueError('Supplemental source has no exact original-product identity link')


def replay(proof,root,receipts):
    from .source_product import verify_product,inspect_product
    if proof.get('schema')!=PROTOCOL:raise ValueError('Wrong research proof')
    request=proof['request'];primary=validate_document(proof['primary_document'],root,receipts)
    if primary[2]['source_url']!=request['source_url']:raise ValueError('Primary request differs')
    candidates=[proof['primary_product']]+[r['product'] for r in proof['supplements']]
    values={};conflicts=set();evidence=[];verified_identity=False
    for index,product in enumerate(candidates):
        if product.get('evidence_protocol')==PROTOCOL:raise ValueError('Recursive research proof forbidden')
        q=deepcopy(request)
        if index:
            entry=proof['supplements'][index-1];secondary=validate_document(entry['document'],root,receipts)
            q['source_url']=secondary[2]['source_url']
            if identity_link(request,primary,secondary)!=entry['identity_link']:raise ValueError('Identity link changed')
        facts,binding=(inspect_product if index==0 else verify_product)(q,product,root,receipts)
        if not binding['contextual_identity']:continue
        verified_identity=True
        for field,value in facts.items():
            if field in values and values[field]!=value:conflicts.add(field)
            values[field]=value
        conflicts.update(binding.get('conflicting_fields',[]));evidence.extend(binding['evidence'])
    for field in conflicts:values.pop(field,None)
    result=dict(item_id=request['item_id'],source_url=request['source_url'],sku=request['sku'],selected_variant=request['sku'],
        declared_variant_untrusted=request.get('variant',''),identity_verified=verified_identity,dimensions_mm={},evidence=evidence,
        evidence_protocol=PROTOCOL,certificate_file='certificates/'+digest(proof)+'.json',
        certificate_sha256=sha256((canonical(proof)+'\n').encode()).hexdigest(),
        notes='Exact-stock research evidence; all contradictory fields quarantined',conflicting_fields=sorted(conflicts))
    for field,value in values.items():
        if field in ('bearing_type','material','unit_mass_g'):result[field]=value
        else:result['dimensions_mm'][field]=value
    return result,values,sorted(conflicts)


def write_document(source,root):
    raw,receipt=source['raw'],source['receipt'];name='sources/'+sha256(raw).hexdigest()+'.body';p=Path(root)/name;p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists() and p.read_bytes()!=raw:raise ValueError('Existing research body differs')
    p.write_bytes(raw);return dict(file=name,receipt=receipt)


def write(request,primary_product,primary_source,supplements,root,receipts):
    proof=dict(schema=PROTOCOL,request=request,primary_product=primary_product,primary_document=write_document(primary_source,root),supplements=[])
    primary=(primary_source['raw'],documentary_text(primary_source['raw'],primary_source['receipt']['content_type']),primary_source['receipt'])
    for product,source in supplements:
        secondary=(source['raw'],documentary_text(source['raw'],source['receipt']['content_type']),source['receipt'])
        proof['supplements'].append(dict(product=product,document=write_document(source,root),identity_link=identity_link(request,primary,secondary)))
    product,_,_=replay(proof,root,receipts);p=Path(root)/product['certificate_file'];p.parent.mkdir(exist_ok=True);p.write_text(canonical(proof)+'\n');return product


def verify(request,proposal,root,receipts):
    root=Path(root).resolve();p=(root/proposal['certificate_file']).resolve()
    if not p.is_relative_to(root):raise ValueError('Research certificate escapes root')
    raw=p.read_bytes()
    if sha256(raw).hexdigest()!=proposal['certificate_sha256']:raise ValueError('Research certificate changed')
    proof=json.loads(raw)
    if proof['request']!=request:raise ValueError('Research stock request differs')
    rebuilt,values,conflicts=replay(proof,root,receipts)
    if rebuilt!=proposal:raise ValueError('Research facts changed')
    if not rebuilt['identity_verified']:raise ValueError('Research identity is not verified')
    return values,dict(evidence=rebuilt['evidence'],contextual_identity=True,evidence_protocol=PROTOCOL,
        certificate_sha256=proposal['certificate_sha256'],conflicting_fields=conflicts)
