"""Replayable source-fact certificate for the mechanical catalog consumer.

Both deterministic facts and optional native model exchanges are revalidated
from exact independently retrieved text. No fabricated model transcript is
needed for a programmatically resolved field. This produces source facts only.
"""
import json
from hashlib import sha256
from pathlib import Path
from .catalog_evidence import prepare_problem,validate_exchange
from .catalog_scope import deterministic_facts,combine
from .loop import canonical,digest

PROTOCOL='validated-source-facts-v1'
PRIMARY_PROTOCOL='validated-source-facts-v2'
BATCH_PROTOCOL='validated-batch-source-facts-v1'


def replay(proof,receipts,root):
    if proof.get('schema') not in (PROTOCOL,PRIMARY_PROTOCOL,BATCH_PROTOCOL):raise ValueError('Unrecognized source fact proof')
    problem=proof['problem'];root=Path(root).resolve()
    for snap in problem['snapshots']:
        p=(root/snap['file']).resolve()
        if not p.is_relative_to(root) or p.read_text()!=snap['text']:raise ValueError('Source certificate text/path mismatch')
    if prepare_problem(problem['request'],problem['snapshots'],receipts,problem['selection_context'])!=problem:raise ValueError('Source context changed')
    records=[deterministic_facts(problem)];primary=None
    if proof['schema']==PRIMARY_PROTOCOL:
        from .primary_product import extract
        source=proof['primary_source'];path=(root/source['file']).resolve()
        if not path.is_relative_to(root):raise ValueError('Primary raw source path escapes catalog')
        raw=path.read_bytes()
        if sha256(raw).hexdigest()!=source['body_sha256']:raise ValueError('Primary raw source changed')
        matching=[r for r in receipts if r.get('body_sha256')==source['body_sha256'] and r.get('source_url')==problem['request']['source_url']]
        if not matching:raise ValueError('Independent primary source receipt missing')
        primary=extract(problem['request'],raw,matching[0])
        if primary is None or primary!=proof['primary_context']:raise ValueError('Primary DOM proof does not replay')
        records.append(dict(facts=primary['facts']))
    for raw in proof['exchanges']:
        validated=validate_exchange(problem,raw)
        if validated['identity_verified']:
            records.append(dict(facts=[f for f in validated['accepted_quotes'] if f['dimension'] not in validated['conflicting_fields']]))
    for proposal in proof.get('proposals',[]):
        from .catalog_evidence import validate_facts
        validated=validate_facts(problem,proposal)
        if validated['identity_verified']:
            records.append(dict(facts=[f for f in validated['accepted_quotes'] if f['dimension'] not in validated['conflicting_fields']]))
    values,conflicts=combine(records);request=problem['request'];identity='selected_variant' in values
    evidence=[];snapshots={s['snapshot_id']:s for s in problem['snapshots']}
    for record in records:
        for fact in record['facts']:
            field=fact['dimension']
            if field not in values or values[field]!=fact['value']:continue
            if 'snapshot_id' in fact:
                snap=snapshots[fact['snapshot_id']];quote=fact.get('identity_context_quote',fact['quote'])
                row=dict(dimension=field,quote=quote,file=snap['file'],sha256=snap['snapshot_id'],url=request['source_url'])
            else:
                row=dict(dimension=field,quote=fact['quote'],file=proof['primary_source']['file'],sha256=primary['raw_body_sha256'],url=request['source_url'],quote_kind='REPLAYED_PRIMARY_DOM_TEXT_OR_ATTRIBUTE',DOM_node=fact['node'],parser=fact['parser'])
            if row not in evidence:evidence.append(row)
    product=dict(item_id=request['item_id'],source_url=request['source_url'],sku=request['sku'],
        selected_variant=request['sku'],declared_variant_untrusted=request.get('variant',''),identity_verified=identity,dimensions_mm={},evidence=evidence,
        notes='Independently revalidated explicit source facts; missing fields remain absent',
        evidence_protocol=proof['schema'],certificate_file='certificates/'+digest(proof)+'.json',certificate_sha256=sha256((canonical(proof)+'\n').encode()).hexdigest())
    for field,value in values.items():
        if field=='selected_variant':continue
        if field in ('bearing_type','material','unit_mass_g'):product[field]=value
        else:product['dimensions_mm'][field]=value
    return product,values,conflicts


def write_product(problem,exchanges,receipts,root,primary_source=None,proposals=None):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    for snap in problem['snapshots']:
        p=(root/snap['file']).resolve()
        if not p.is_relative_to(root):raise ValueError('Source path escapes catalog')
        p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists() and p.read_text()!=snap['text']:raise ValueError('Existing source file differs')
        p.write_text(snap['text'])
    proof=dict(schema=PROTOCOL,problem=problem,exchanges=exchanges)
    if proposals is not None:proof.update(schema=BATCH_PROTOCOL,proposals=proposals)
    if primary_source is not None:
        from .primary_product import extract
        raw=primary_source['raw'];context=extract(problem['request'],raw,primary_source['receipt'])
        if context is not None:
            name='sources/'+context['raw_body_sha256']+'.html';p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
            if p.exists() and p.read_bytes()!=raw:raise ValueError('Existing primary source differs')
            p.write_bytes(raw);proof.update(schema=PRIMARY_PROTOCOL,primary_source=dict(file=name,body_sha256=context['raw_body_sha256']),primary_context=context)
    product,_,_=replay(proof,receipts,root);target=root/product['certificate_file'];target.parent.mkdir(exist_ok=True)
    target.write_text(canonical(proof)+'\n');return product


def inspect_product(request,proposal,root,receipts):
    """Replay all integrity checks; missing identity is evidence absence, not corruption."""
    if proposal.get('evidence_protocol')=='validated-researched-source-facts-v1':
        from .research_product import verify
        return verify(request,proposal,root,receipts)
    root=Path(root).resolve();p=(root/proposal['certificate_file']).resolve()
    if not p.is_relative_to(root):raise ValueError('Certificate path escapes catalog')
    raw=p.read_bytes()
    if sha256(raw).hexdigest()!=proposal['certificate_sha256']:raise ValueError('Source proof bytes changed')
    proof=json.loads(raw)
    if proof['problem']['request']!=request:raise ValueError('Exact stock request changed')
    rebuilt,values,conflicts=replay(proof,receipts,root)
    if rebuilt!=proposal:raise ValueError('Product reconstruction failed')
    if not rebuilt['identity_verified']:
        return {},dict(evidence=[],contextual_identity=False,certificate_sha256=proposal['certificate_sha256'],
                       evidence_protocol=proof['schema'],conflicting_fields=conflicts)
    return {k:v for k,v in values.items() if k!='selected_variant'},dict(evidence=rebuilt['evidence'],
        contextual_identity=True,certificate_sha256=proposal['certificate_sha256'],evidence_protocol=proof['schema'],conflicting_fields=conflicts)


def verify_product(request,proposal,root,receipts):
    facts,binding=inspect_product(request,proposal,root,receipts)
    if not binding['contextual_identity']:raise ValueError('Product identity is not verified')
    return facts,binding
