"""Replay exact selected McMaster specification-table facts from captured DOM.

No SKU lookup table, inferred bearing subtype, or designer values. Unsupported
labels remain missing. Indented dimensions require their explicit parent label.
"""
import re
from hashlib import sha256
from urllib.parse import urlsplit
from .fact_grounding import MATERIALS

def stock(url):
 p=urlsplit(url)
 if p.scheme!='https' or p.hostname not in ('mcmaster.com','www.mcmaster.com') or p.username or p.password:return None
 m=re.fullmatch(r'/([0-9]+[A-Z][0-9]+)/?',p.path)
 return m.group(1) if m else None

def extract(request,raw,receipt):
 from .primary_product import DOM
 sku=request['sku']
 if stock(request['source_url'])!=sku:return None
 if receipt.get('status')!='FETCHED' or receipt.get('http_status')!=200 or receipt.get('body_sha256')!=sha256(raw).hexdigest() or receipt.get('source_url')!=request['source_url']:raise ValueError('Supplier DOM receipt mismatch')
 if stock(receipt.get('final_url',''))!=sku:raise ValueError('Supplier redirects to different stock')
 d=DOM();d.feed(raw.decode('utf-8'));d.close()
 roots=[i for i,n in enumerate(d.nodes) if n['attrs'].get('data-detail-container')=='true']
 roots=[i for i in roots if any('_productDetailPartNumber_' in d.nodes[k]['attrs'].get('class','') and d.text(k)==sku for k in d.descendants(i))]
 if len(roots)!=1:return None
 root=roots[0];nodes=list(d.descendants(root))
 identities=[k for k in nodes if '_productDetailPartNumber_' in d.nodes[k]['attrs'].get('class','')]
 if any(d.text(k)!=sku for k in identities):raise ValueError('Conflicting supplier stock identity')
 facts=[dict(dimension='selected_variant',value=None,quote=sku,node=identities[0],parser='selected-stock-URL-and-product-DOM')];blocks=[];section=''
 labels={'Length':'length','Installed Length':'length','Width':'width','Overall Width':'width','For Shaft Diameter':'bore','Shaft Diameter':'bore','Bore Diameter':'bore','ID':'bore','OD':'od','Outside Diameter':'od','Outer Diameter':'od','Drive Size':'drive_size','Head Diameter':'head_diameter','Head Height':'head_height'}
 for i in nodes:
  n=d.nodes[i]
  if n['tag']!='tr' or d.hidden(i):continue
  cells=[k for k in n['children'] if isinstance(k,int) and d.nodes[k]['tag'] in ('th','td')]
  if len(cells)!=2:continue
  label,value=[d.text(k) for k in cells]
  if not value:section=label;continue
  if 'indented' in n['attrs'].get('class',''):label=section+' '+label
  else:section=''
  quote=label+' | '+value;blocks.append(dict(node=i,label=label,value=value,text=quote))
  def add(field,v):facts.append(dict(dimension=field,value=v,quote=quote,node=i,parser='selected-stock-specification-cell'))
  if label=='Thread Size':
   m=re.fullmatch(r'M(\d+(?:\.\d+)?)\s*[×x]\s*\d+(?:\.\d+)?\s*mm',value)
   if m:add('diameter',float(m.group(1)))
  if label=='Material':
   values={k for k,pattern in MATERIALS.items() if re.search(pattern,value,re.I)}
   if len(values)==1:add('material',next(iter(values)))
  if label in labels:
   m=re.fullmatch(r'(\d+(?:\.\d+)?|\.\d+)\s*(mm|in\.|inch|inches|")',value)
   if m:add(labels[label],float(m.group(1))*(1 if m.group(2)=='mm' else 25.4))
 return dict(schema='selected-mcmaster-specification-dom-v1',source_url=request['source_url'],sku=sku,raw_body_sha256=sha256(raw).hexdigest(),primary_blocks=blocks,facts=facts,missing_facts_not_inferred=True)
