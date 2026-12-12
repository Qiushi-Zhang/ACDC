"""Selective retrieval -> fact acquisition -> replayable catalog publication.

The caller first runs the mechanical worker. This adapter only visits exact
stock requests that still lack evidence. Invalid/category URLs require no web
or model call. No submission/model identity selects a rule or changes a score.
"""
import csv,json,time
from hashlib import sha256
from pathlib import Path
from .catalog_evidence import prepare_problem
from .catalog_scope import run_scope,validated_exchanges
from .source_product import write_product
from .loop import canonical,digest

FIELDS={
 'bearing':['selected_variant','bore','od','width','material','bearing_type'],
 'screw':['selected_variant','diameter','length','head_diameter','head_height','drive_size','material'],
 'insert':['selected_variant','diameter','length','material'],
 'shaft':['selected_variant','diameter','length','material'],
}


def requests(source):
    # Standalone parent runs outside the CAD worker's bootstrapped interpreter.
    # Verify the same pinned read-only legacy predicate before importing it.
    import bootstrap
    bootstrap.activate()
    from catalog_stock_selections import expand_requests
    from procurement import exact_url
    with (Path(source)/'purchase_bom.csv').open() as handle:rows=list(csv.DictReader(handle))
    pending=[];skipped=[]
    for row in rows:
        if row['supplier']=='supplied':continue
        if not exact_url(row['source_url'],row['sku']):
            skipped.append(dict(item_id=row['item_id'],reason='Verified non-exact SKU URL; no evidence call can repair the submitted URL'))
            continue
        for expanded in expand_requests(source,row):
            kind=expanded['request']['declared_selection']['kind']
            if kind not in FIELDS:
                skipped.append(dict(item_id=expanded['request']['item_id'],reason='No validated dimension adapter for kind '+kind));continue
            pending.append(dict(expanded,fields=FIELDS[kind]))
    return sorted(pending,key=lambda r:digest(r)),skipped


def needs_research(result,audit_source_gaps=False):
    """Research decision-blocking catalog gaps, or an explicitly requested audit."""
    rows=[r for r in result.get('results',[]) if r.get('id')=='catalog']
    return bool(rows) and (audit_source_gaps or rows[0].get('status')!='DECIDED' or rows[0].get('evidence',{}).get('sourcing_credit',{}).get('unresolved_units',0)>0)


def acquire(entries,collector,transport,root,model,binding,deadline,allow_agentic=True,max_calls=8,research_sources=False):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    if (root/'complete.json').exists():raise ValueError('Catalog output already published; do not overwrite an evaluation input')
    products=[];receipts=[];scopes=[];failures=[];calls=0
    for entry in entries:
        if time.monotonic()>=deadline:
            failures.append(dict(item_id=entry['request']['item_id'],reason='DEADLINE'));continue
        request=entry['request'];folder=root/'acquisition'/digest(entry);folder.mkdir(parents=True,exist_ok=True)
        try:
            if research_sources and allow_agentic and calls<max_calls:
                from .source_research import research
                result=research(request,entry['fields'],collector,transport,folder,model,binding,deadline,
                                max_agent_calls=min(6,max_calls-calls))
                # The complete evidence directory is copied with relative
                # paths intact. Its product is reissued into the catalog root
                # so the real consumer can replay every cited byte.
                from .research_product import PROTOCOL
                import shutil
                for subdir in ('sources','certificates'):
                    for p in (folder/subdir).rglob('*'):
                        if not p.is_file():continue
                        target=root/p.relative_to(folder);target.parent.mkdir(parents=True,exist_ok=True)
                        if target.exists() and target.read_bytes()!=p.read_bytes():raise ValueError('Conflicting research evidence files')
                        shutil.copyfile(p,target)
                from .source_product import verify_product
                if result['product'] is not None:
                    verify_product(request,result['product'],root,result['receipts'])
                    products.append(result['product'])
                calls+=result['agent_calls']
                receipts.extend(r for r in result['receipts'] if r not in receipts)
                result.update(item_id=request['item_id']);scopes.append(result)
                continue
            bundle_path=collector.acquire(request,entry['fields'],deadline)
            bundle=json.loads(bundle_path.read_text())
            if bundle['origin']!='independent_retrieval' or bundle['request']!=request:
                raise ValueError('Collector request/origin binding differs')
            snaps=[]
            for s in bundle['snapshots']:
                path=(bundle_path.parent/s['file']).resolve()
                if not path.is_relative_to(bundle_path.parent):raise ValueError('Retrieved text path escapes bundle')
                text=path.read_text()
                # Content addressed names avoid source.txt collisions between
                # different products. Text and receipt hashes remain unchanged.
                snaps.append(dict(s,file='sources/'+s['snapshot_id']+'.txt',text=text))
            problem=prepare_problem(request,snaps,bundle['receipts'],entry['context'])
            primary_source=None
            if hasattr(collector,'source_body'):
                from .primary_product import extract
                candidate=collector.source_body(bundle_path)
                if extract(request,candidate['raw'],candidate['receipt']) is not None:primary_source=candidate
            scoped=dict(binding,input=digest([binding['input'],problem,primary_source['receipt']['body_sha256'] if primary_source else None]),policy=digest([binding['policy'],entry['fields']]))
            result=run_scope(problem,entry['fields'],model,transport,folder/'journal.sqlite',scoped,deadline,
                             allow_agentic=allow_agentic and calls<max_calls,primary_source=primary_source)
            calls+=result['agent_calls']
            exchanges=validated_exchanges(problem,model,folder/'journal.sqlite',scoped)
            product=write_product(problem,exchanges,bundle['receipts'],root,primary_source=primary_source)
            products.append(product);receipts.extend(r for r in bundle['receipts'] if r not in receipts)
            result.update(item_id=request['item_id'],binding=scoped)
            (folder/'scope.json').write_text(canonical(result)+'\n');scopes.append(result)
        except Exception as exc:
            calls+=getattr(exc,'research_agent_calls',0)
            failure=dict(item_id=request['item_id'],error=type(exc).__name__,reason=str(exc))
            failures.append(failure);(folder/'failure.json').write_text(canonical(failure)+'\n')
    (root/'catalog.json').write_text(canonical(dict(products=products))+'\n')
    (root/'receipts.json').write_text(canonical(dict(records=receipts))+'\n')
    complete=dict(status='COMPLETE',catalog_sha256=sha256((root/'catalog.json').read_bytes()).hexdigest(),
                  receipts_sha256=sha256((root/'receipts.json').read_bytes()).hexdigest(),
                  meaning='Transport terminated; missing facts remain explicit, not catalog/criterion acceptance')
    (root/'complete.json').write_text(canonical(complete)+'\n')
    summary=dict(agent_calls=calls,scopes=scopes,failures=failures,products=len(products),
                 complete_source_scopes=sum(r['status']=='COMPLETE' for r in scopes),mechanical_evaluation_complete=False)
    (root/'acquisition.json').write_text(canonical(summary)+'\n');return summary
