"""Admission bookkeeping shared with scored checks; no engineering or web verdict."""
import csv
from collections import Counter
from urllib.parse import urlsplit
from assembly_sequence import trace, required_connections
from procurement import exact_url
from purchase_rows import load


def assembly_errors(man, structural, plan):
    errors=[]
    for op in plan.get('operations',[]):
        if not isinstance(op.get('instances'),list) or any(not isinstance(x,str) for x in op['instances']):
            errors.append(str(op.get('id'))+': instances must be a list of occurrence IDs')
        if not isinstance(op.get('completes_joints',[]),list):
            errors.append(str(op.get('id'))+': completes_joints must be a list')
    if errors:return errors
    result=trace(plan,{p['instance_id'] for p in man['instances']},required_connections(man,structural))
    for key in ('missing','never_installed','wrong_final_pose','incomplete_joints'):
        if result[key]:errors.append('assembly_plan.json '+key+': '+', '.join(result[key]))
    for issue in result['missing_evidence']:
        errors.append('assembly_plan.json '+str(issue))
    return errors


def purchase_errors(source,man,support,plan,fixture_ids=()):
    errors=[];meta={p['instance_id']:p for p in man['instances']};known=set(meta)
    with (source/'bom.csv').open(newline='') as f:bom_rows=list(csv.DictReader(f))
    bom={r.get('instance_id'):r for r in bom_rows}
    if len(bom)!=len(bom_rows) or set(bom)!=known:
        errors.append('bom.csv: exactly one row per manifest occurrence is required')
    for i,p in meta.items():
        kind=bom.get(i,{}).get('kind')
        expected='printed' if p.get('material')=='PLA' else 'supplied_motor' if p.get('material')=='supplied_motor' else 'purchased'
        if (expected in ('printed','supplied_motor') and kind!=expected) or (expected=='purchased' and kind not in ('purchased','nominal_purchased')):
            errors.append('bom.csv '+i+': kind disagrees with manifest material class')
    # Supplied status is established by the manifest AND BOM, never a purchase-row escape.
    supplied={i for i,p in meta.items() if p.get('material')=='supplied_motor'}
    marked={i for i,r in bom.items() if r.get('kind')=='supplied_motor'}
    if supplied!=marked:errors.append('bom.csv: supplied_motor classifications must match the design manifest')
    required={i for i,r in bom.items() if r.get('kind') not in ('printed','supplied_motor')}
    external={m['screw'] for m in plan.get('external_mounts',[]) if isinstance(m,dict) and isinstance(m.get('screw'),str)}-known
    required|=external;known|=set(fixture_ids)
    covered=[];item_ids=[]
    for r in load(source/'purchase_bom.csv',known):
        prefix='purchase_bom.csv '+str(r.get('item_id'))+': ';ids=r['occurrence_list'];item_ids.append(r['item_id'])
        if r['format_errors']:errors.extend(prefix+e for e in r['format_errors']);continue
        if r['supplier'] not in ('supplied','amazon','mcmaster'):errors.append(prefix+'supplier must be exactly supplied, amazon, or mcmaster')
        if r['supplier']=='supplied':
            if not ids or not set(ids)<=supplied:errors.append(prefix+'only benchmark-supplied motor occurrences may use supplier=supplied')
            continue
        if set(ids)&supplied:errors.append(prefix+'supplied motor is excluded from purchasing; use supplier=supplied or omit its purchase row')
        covered+=ids
        if not exact_url(r['source_url'],r['sku']):errors.append(prefix+'exact Amazon ASIN or McMaster part URL matching sku required; no search/category/placeholder links')
        host=urlsplit(r['source_url']).hostname or ''
        expected='amazon' if 'amazon' in host else 'mcmaster'
        if r['supplier'].lower().replace('-','')!=expected:errors.append(prefix+'supplier must match the product URL')
        if not ids or len(ids)!=len(set(ids)) or not set(ids)<=required:errors.append(prefix+'occurrence_ids must name unique required purchased occurrences')
        remaining=set(ids);units=0
        for bearing in support.get('bearings',[]):
            rings=set(bearing['solids'])
            if remaining&rings:
                if not rings<=remaining:errors.append(prefix+'all modeled solids of bearing '+str(bearing.get('id'))+' must be grouped in one product row')
                remaining-=rings;units+=1
        units+=len(remaining)
        if r['quantity']!=units:errors.append(prefix+f'quantity must be {units} physical units installed, not number of packs')
        for i in ids:
            if i not in external and bom.get(i,{}).get('source_url')!=r['source_url']:errors.append(prefix+'BOM source_url mismatch for '+i)
    if len(item_ids)!=len(set(item_ids)):errors.append('purchase_bom.csv: item_id must be unique')
    counts=Counter(covered)
    missing=sorted(required-set(covered));extra=sorted(set(covered)-required);duplicates=sorted(i for i,n in counts.items() if n>1)
    for label,values in [('missing',missing),('extra',extra),('duplicate',duplicates)]:
        if values:errors.append('purchase_bom.csv '+label+' occurrences: '+', '.join(values))
    return errors
