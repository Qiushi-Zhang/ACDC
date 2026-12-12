"""Repair absent catalog requests without trusting an unbound response.

Existing bound results, including explicit unavailable results, are not retried.
All helper usage lives under the current evaluator attempt and its watchdog.
"""
import json,shutil,time,threading
from pathlib import Path
from common import ROOT,read,write
from purchase_rows import load,products
from catalog_transport.catalog_requests import extraction_request,response_matches,bind_responses
from catalog_transport.catalog_retrieval import prepare_snapshots,EXTRACTION_INSTRUCTIONS

def missing_requests(requests,responses):
    return [p for p in requests if not any(response_matches(p,r) for r in responses)]

def complete(source,run,catalog,allow):
    requests=products(load(source/'purchase_bom.csv'))
    old=read(catalog/'workspace/catalog.json').get('products',[]) if (catalog/'workspace/catalog.json').exists() else []
    pending=missing_requests(requests,old)
    write(run/'catalog_request_coverage.json',{'requested':requests,'missing_requests':pending,'interpretation_allowed':allow})
    if not pending or not allow:return catalog
    stage=run/'catalog_request_completion';stage.mkdir()
    write(stage/'inputs/products.json',[extraction_request(p) for p in pending])
    prepare_snapshots(pending,stage,time.monotonic()+90,threading.Event())
    prompt=(ROOT/'rules/catalog_interpretation_prompt.txt').read_text()+EXTRACTION_INSTRUCTIONS
    from agent import call
    call(stage,prompt)
    facts=read(stage/'workspace/catalog.json')['products'];bind_responses(pending,facts)
    # Preserve actual retrieved paths/hashes; old response files retain their origin.
    merged=run/'catalog_completed';(merged/'workspace').mkdir(parents=True)
    rows=[]
    for prefix,folder,items in [('original',catalog,old),('completion',stage,facts)]:
        for item in items:
            item=json.loads(json.dumps(item))
            for ev in item.get('evidence',[]):
                rel=ev.get('file','').removeprefix('/workspace/');src=(folder/'workspace'/rel).resolve()
                if not src.is_relative_to((folder/'workspace').resolve()):raise ValueError('Catalog evidence escapes workspace')
                dst=merged/'workspace'/prefix/rel
                if src.is_file():dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
                ev['file']=prefix+'/'+rel
            rows.append(item)
    write(merged/'workspace/catalog.json',{'products':rows})
    return merged
