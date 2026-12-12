"""Typed boundary between catalog agent interpretation and CAD checks.

The existing bounded catalog agent returns source-bound identity and facts.
This consumer emits IDENTIFIED/UNRESOLVED, never an engineering YES/NO.
Only independently retrieved and hash/quote/variant-checked facts cross it.
"""
import hashlib,json

VERSION='purchased-part-result-v1'

def resolve(request,proposal,root,receipts,units,verify_facts):
    facts,binding=verify_facts(request,proposal,root,receipts)
    evidence=binding.get('evidence',[])
    identity_ok=bool(evidence) and 'reason' not in binding
    members=[n for u in units for n in u['members']]
    if len(members)!=len(set(members)):
        identity_ok=False
        binding=dict(reason='Ambiguous occurrence mapping',evidence=evidence)
        facts={}
    identity=dict(source_url=request['source_url'],sku=request['sku'],
                  selected_variant=proposal.get('selected_variant',''))
    source_hashes=sorted({e['sha256'] for e in evidence})
    cache_material=dict(schema=VERSION,identity=identity,source_hashes=source_hashes,facts=facts)
    fingerprint=hashlib.sha256(json.dumps(cache_material,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(schema=VERSION,status='IDENTIFIED' if identity_ok else 'UNRESOLVED',
                item_id=request['item_id'],canonical_identity=identity,
                purchased_units=[dict(id=u['id'],kind=u['kind'],members=list(u['members'])) for u in units],
                facts=facts if identity_ok else {},binding=binding,
                source_hashes=source_hashes,evidence_fingerprint=fingerprint,
                engineering_verdict=None,
                scope='Catalog identity and source-supported facts only; geometry, support and assembly are checked independently')
