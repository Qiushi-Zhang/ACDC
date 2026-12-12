"""Verify evaluator-retrieved catalog facts and once-only purchased units.

Catalog interpretation is separate from this deterministic consumer. Designer
source files, saved web snippets and numeric claims cannot satisfy this check.
"""
import hashlib,json,math,time
from pathlib import Path
from outcomes import answer,unavailable

def _classify_result(evidence):
    """Decide the purchasing conjunction without hiding missing sub-evidence.

    Only the deterministic consumer creates ``failures``. A missing fact is
    never one: it remains in ``gaps`` even when another necessary condition is
    independently disproved. Invalid declarations still take precedence.
    """
    evidence = dict(evidence)
    if evidence['input_errors']:
        return unavailable('SUBMISSION_ERROR','catalog',evidence)
    evidence['all_subchecks_resolved'] = not evidence['gaps']
    if evidence['failures']:
        evidence['decision_rule'] = ('Verified necessary-condition failure decides '
            'purchasing NO; remaining source facts are explicitly unverified')
        return answer('NO','catalog',evidence)
    if evidence.get('source_policy_zeros'):
        evidence['decision_rule']='Unverified sourcing fails under bounded-unverified-sourcing-zero-v1; unknown facts remain absent'
        return answer('NO','catalog',evidence)
    if evidence['gaps']:
        return unavailable('PIPELINE_GAP','catalog',evidence)
    return answer('YES','catalog',evidence)

def classify_result(evidence):
    # Bind credit AFTER final classification adds its explanatory metadata.
    evidence=dict(evidence);evidence.pop('sourcing_credit',None)
    result=_classify_result(evidence)
    if 'sourcing_population' in result['evidence']:
        from sourcing_credit import certificate
        ev=result['evidence'];ev['sourcing_credit']=certificate(ev['sourcing_population'],ev)
    return result


def bound_facts(request,proposal,root,receipts):
    if proposal.get('evidence_protocol') in ('validated-source-facts-v1','validated-source-facts-v2','validated-researched-source-facts-v1','validated-batch-source-facts-v1'):
        import sys
        development_root=Path(__file__).resolve().parents[2]
        if str(development_root) not in sys.path:sys.path.insert(0,str(development_root))
        from supervisor.source_product import verify_product
        # A corrupt evaluator-owned certificate is an integrity failure, not
        # missing supplier evidence eligible for a sourcing policy zero.
        return verify_product(request,proposal,root,receipts)
    from catalog_selection import matches_product
    from catalog_context_binding import qualified_context
    contextual,conflicts=qualified_context(request,proposal,root)
    identity_bound=contextual if request.get('selection_key') else (matches_product(request,proposal) or contextual)
    if proposal.get('source_url')!=request['source_url'] or proposal.get('sku')!=request['sku'] or not identity_bound:
        return {},dict(reason='No unique exact product/variant binding')
    if proposal.get('identity_verified') is not True:return {},dict(reason='Exact identity not verified')
    accepted=[]
    root=Path(root).resolve()
    for ev in proposal.get('evidence',[]):
        path=(root/ev.get('file','')).resolve()
        if not path.is_relative_to(root) or not path.is_file():continue
        raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if ev.get('sha256')!=digest or not ev.get('quote') or ev['quote'] not in raw.decode('utf-8',errors='replace'):continue
        if ev.get('url')!=request['source_url']:continue
        # Receipt is authored by retrieval transport, outside the helper's output
        # directory. A helper-created text file plus a self-computed hash is not
        # independent source evidence.
        if not any(r.get('source_url')==request['source_url'] and r.get('text_sha256')==digest and r.get('status')=='FETCHED' for r in receipts):continue
        accepted.append(ev)
    keys={e.get('dimension') for e in accepted}-conflicts
    if request.get('variant') and 'selected_variant' not in keys:return {},dict(reason='Selected variant lacks bound evidence')
    dimensions={}
    for k,v in proposal.get('dimensions_mm',{}).items():
        if k in keys and isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0:dimensions[k]=v
    mass=proposal.get('unit_mass_g')
    if 'unit_mass_g' in keys and isinstance(mass,(int,float)) and not isinstance(mass,bool) and math.isfinite(mass) and mass>0:dimensions['unit_mass_g']=mass
    for field in ('material','bearing_type'):
        if field in keys and isinstance(proposal.get(field),str) and proposal[field]:dimensions[field]=proposal[field]
    return dimensions,dict(evidence=accepted,interpretation=proposal,**(dict(unresolved_fields=sorted(conflicts),conflict_policy='All contradictory field values discarded; neither chosen') if conflicts else {}))

def evaluate(ctx,args):
    from procurement import exact_url
    docs=ctx['documents'];units=docs['purchase_unit_groups.json']['units'];rows=docs['purchase_bom.csv']
    man={p['instance_id']:p for p in docs['design_manifest.json']['instances']}
    inventory=ctx['job_results'].get('inventory',{})
    if inventory.get('status')!='DECIDED':return unavailable('EXECUTION_ERROR','catalog',dict(reason='Measured inventory unavailable'))
    parts={r['instance_id']:r for r in inventory['evidence']['parts']}
    external_screws=set();external={};screw_records={s['id']:s for s in docs['structural_interfaces.json'].get('installed_screws',[])}
    if 'external_mounting.json' in docs:
        from cad import objects
        from countersunk_dimensions import measure
        external=objects(ctx['source']/'external_mounting.step')
        for group in docs['external_mounting.json']['groups']:
            for screw in group['interfaces']['installed_screws']:
                n=screw['id'];external_screws.add(n);screw_records[n]=screw
                parts[n]=dict(countersunk_dimensions=measure(external[n]))
    nominal=docs['structural_interfaces.json']['nominal_inserts']
    native={r['id'] for r in docs.get('_nominal_extensions',{}).get('native_threads',[])}
    logical={r['id']:r for r in nominal if r['id'] not in native}
    required={n for n,p in man.items() if 'SUPPLIED' not in p['roles'] and 'CUSTOM_PRINTED' not in p['roles']}|set(logical)|external_screws
    from purchase_inventory import classify
    purchase=classify(docs,external_screws)
    if purchase['unresolved_native']:
        return unavailable('PIPELINE_GAP','catalog',dict(reason='Supplied native-thread identities unresolved',identities=purchase['unresolved_native']))
    units=purchase['units'];coverage=purchase['coverage']
    failures=list(purchase['problems']);gaps=[];items=[];unit_facts={};resolutions=[];modifications=[];input_errors=[]
    path=ctx.get('catalog')
    if path:
        path=Path(path).resolve()
        if path.is_relative_to(ctx['source']):raise ValueError('Designer directory cannot provide evaluator catalog facts')
        # Purchasing evidence depends on measured inventory and exact selection,
        # not completion of independent assembly, transmission or strength jobs.
        if not (path/'complete.json').exists():
            from execution import write
            write(ctx['output']/'catalog_request.json',dict(source=str(ctx['source']),source_step_sha256=hashlib.sha256((ctx['source']/'assembly.step').read_bytes()).hexdigest(),destination=str(path)))
            stop=time.monotonic()+ctx.get('catalog_wait_seconds',1200)
            while not (path/'complete.json').exists():
                if time.monotonic()>=stop:return unavailable('EXECUTION_ERROR','catalog',dict(reason='Catalog transport did not complete within bounded wait'))
                time.sleep(.2)
        completion=json.loads((path/'complete.json').read_text())
        if completion.get('status')!='COMPLETE' or any(completion.get(k+'_sha256')!=hashlib.sha256((path/(k+'.json')).read_bytes()).hexdigest() for k in ('catalog','receipts')):
            return unavailable('EXECUTION_ERROR','catalog',dict(reason='Independent catalog completion/hash verification failed'))
        record=json.loads((path/'catalog.json').read_text());receipts=json.loads((path/'receipts.json').read_text())['records']
        products=record.get('products',[])
    else:path=ctx['output'];products=[];receipts=[]
    for row in rows:
        if row['supplier']=='supplied':continue
        selected=[u for u in units if u['item_id']==row['item_id']]
        memberids=[n.strip() for n in row['occurrence_ids'].split(';') if n.strip()]
        if int(row['quantity'])!=len(selected) or sorted(memberids)!=sorted(n for u in selected for n in u['members']):
            failures.append(dict(item_id=row['item_id'],reason='Purchase quantity/unit membership mismatch'))
        if not exact_url(row['source_url'],row['sku']):
            failures.append(dict(item_id=row['item_id'],reason='Product is not an exact allowed Amazon/McMaster SKU URL'));continue
        # New controller supplies one exact transcript for each distinct stock
        # selection. Legacy single-product receipts remain readable for audits.
        from catalog_stock_selections import expand_requests
        expanded=expand_requests(ctx['source'],row) if any(p.get('item_id','').startswith(row['item_id']+'::') for p in products) else []
        selected_requests={uid:e['request'] for e in expanded for uid in e['unit_ids']}
        for unit in selected:
            request=selected_requests.get(unit['id'],row)
            candidates=[p for p in products if p.get('item_id')==request['item_id']]
            if len(candidates)!=1:
                gaps.append(dict(unit=unit['id'],reason='Independent exact stock selection unavailable'));continue
            from purchased_part_result import resolve
            resolution=resolve(request,candidates[0],path,receipts,[unit],bound_facts)
            resolutions.append(resolution)
            from execution import write
            write(ctx['output']/'purchased_part_resolution.json',dict(schema='purchased-part-results-v1',records=resolutions))
            if resolution['status']!='IDENTIFIED':
                gaps.append(dict(unit=unit['id'],reason='Purchased-part identity/evidence is unresolved',resolution=resolution));continue
            dimensions=resolution['facts'];binding=resolution['binding']
            expected={};kind=unit['kind'];members=unit['members']
            if kind=='bearing':
                matches=[b for b in docs['rotational_support.json']['bearings'] if {b['inner_ring']['instance'],b['outer_ring']['instance']}==set(members)]
                if len(matches)!=1:gaps.append(dict(unit=unit['id'],reason='Unit not bound to one measured bearing'));continue
                b=matches[0];inn=parts[b['inner_ring']['instance']]['turned_dimensions'];outer=parts[b['outer_ring']['instance']]['turned_dimensions']
                if inn.get('status')!='PASS' or outer.get('status')!='PASS':gaps.append(dict(unit=unit['id'],reason='Bearing dimensions unavailable'));continue
                expected=dict(bore=inn['dimensions_mm']['bore'],od=outer['dimensions_mm']['od'],width=outer['dimensions_mm']['width'],bearing_type=b['type'])
            elif kind=='insert' and len(members)==1 and members[0] in logical:
                r=logical[members[0]];expected=dict(diameter=float(r['thread'][1:]),length=r['insert_length_mm'])
            elif kind=='screw' and len(members)==1:
                d=parts[members[0]]['countersunk_dimensions']
                if d.get('status')=='PASS':
                    expected=dict(d['dimensions_mm'])
                    drive=screw_records[members[0]]['driver']['drive_id']
                    sizes={'HEX_1P3':1.3,'HEX_1P5':1.5,'HEX_2P0':2.,'HEX_2P5':2.5,'hex_socket_1.3mm':1.3,'hex_socket_1.5mm':1.5,'hex_socket_2.0mm':2.,'hex_socket_2.5mm':2.5}
                    if drive not in sizes:gaps.append(dict(unit=unit['id'],reason='Catalog drive adapter unavailable'));continue
                    expected['drive_size']=sizes[drive]
            elif kind=='shaft' and len(members)==1:
                d=parts[members[0]]['turned_dimensions']
                if d.get('status')=='PASS':expected=dict(diameter=d['dimensions_mm']['od'],length=d['dimensions_mm']['width'])
            if not expected:gaps.append(dict(unit=unit['id'],reason='Purchased geometry requires another dimension adapter'));continue
            physical_materials={man[n]['material'] for n in members if n in man}
            if physical_materials:
                if len(physical_materials)!=1:failures.append(dict(unit=unit['id'],reason='Unit material declarations disagree'))
                else:expected['material']=next(iter(physical_materials))
            # A supplier's stock length is not automatically the finished CAD
            # length. Shortening needs its own manufacturing/process model.
            stock=request.get('declared_selection',{}).get('declared_stock',{})
            if kind=='screw' and 'stock_length_mm' in stock:
                stock_length=float(stock['stock_length_mm'])
                if not math.isfinite(stock_length) or stock_length<=0:raise ValueError('Invalid declared stock length')
                if 'length' in expected and abs(expected['length']-stock_length)>.05:
                    from catalog_stock_selections import selection_context
                    from stock_modification import check
                    context=selection_context(ctx['source'],row)
                    schedule=[r for r in context['declared_screw_schedule'] if r['instance_id']==members[0]]
                    shape=external[members[0]] if members[0] in external else ctx['shapes'][members[0]]
                    certificate=check(shape,d,schedule[0] if len(schedule)==1 else None,dimensions)
                    modifications.append(dict(unit=unit['id'],certificate=certificate))
                    if certificate['status']=='NO':failures.append(dict(unit=unit['id'],reason=certificate['reason'],modification=certificate))
                    elif certificate['status']=='REJECTED_INPUT':input_errors.append(dict(unit=unit['id'],reason=certificate['reason']))
                    elif certificate['status']!='CERTIFIED':gaps.append(dict(unit=unit['id'],reason=certificate['reason'],modification=certificate))
                expected['length']=stock_length
            missing=[k for k in expected if k not in dimensions]
            if missing:gaps.append(dict(unit=unit['id'],reason='Catalog lacks verified selected-product dimensions',missing=missing))
            for key,value in expected.items():
                if key=='bearing_type' and key in dimensions:
                    from catalog_bearing_type import compare
                    classification=compare(value,dimensions[key])
                    if classification=='UNRESOLVED':
                        gaps.append(dict(unit=unit['id'],reason='Catalog bearing classification does not establish the required subtype',required=value,sourced=dimensions[key]))
                        continue
                    if classification=='YES':continue
                mismatch=(value!=dimensions[key] if isinstance(value,str) else abs(value-dimensions[key])>.05) if key in dimensions else False
                if mismatch:
                    failures.append(dict(unit=unit['id'],dimension=key,cad_mm=value,catalog_mm=dimensions[key],reason='Measured CAD/catalog mismatch'))
            # Release15 uses an explicit CAD aluminum proxy for metric mass.
            # Preserve any verified source mass as optional evidence, but it is
            # no longer a source-completeness prerequisite. Identity, subtype,
            # real material conformity and dimensions remain checked above.
            unit_facts[unit['id']]=dict(unit=unit,dimensions=dimensions,cad_dimensions=expected,binding=binding)
            items.append(dict(item_id=row['item_id'],unit=unit['id'],selection_request=request,dimensions=dimensions,binding=binding))
    evidence=dict(required_occurrences=sorted(required),external_screws=sorted(external_screws),covered_occurrences=coverage,units=unit_facts,
                  failures=failures,gaps=gaps,input_errors=input_errors,stock_modifications=modifications,items=items,purchased_part_resolutions=resolutions,supplied_annotations=purchase['annotations'],nominal_receiver_policy='M2/M3 nominal holes; no literal STI dimensions')
    if ctx.get('catalog') and (path/'batch_policy.json').exists():
        raw_policy=(path/'batch_policy.json').read_bytes()
        if completion.get('batch_policy_sha256')!=hashlib.sha256(raw_policy).hexdigest():raise ValueError('Sourcing policy receipt changed')
        from supervisor.catalog_pipeline import requests
        from sourcing_policy import apply
        entries,_=requests(ctx['source'])
        evidence=apply(evidence,json.loads(raw_policy),entries)
    evidence['sourcing_population']=units
    return classify_result(evidence)
