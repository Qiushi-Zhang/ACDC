"""Purchased-unit coverage, exact URL identity, and catalog-to-CAD dimensions.
Catalog prose interpretation is the optional CLI call; comparisons are programs.
"""
import csv,math,re
from urllib.parse import urlparse
from pathlib import Path
from common import read,write,sha,finding
from catalog_selection import matches_product
from purchase_rows import load as load_purchase_rows

def exact_url(url,sku):
    if not isinstance(url,str) or not isinstance(sku,str) or not sku:return False
    try:p=urlparse(url);host=p.hostname or '';port=p.port
    except ValueError:return False
    if p.scheme!='https' or p.username or p.password or port is not None:return False
    if host in ['amazon.com','www.amazon.com']:
        hits=re.findall(r'/(?:dp|gp/product)/([A-Z0-9]{10})(?=/|$)',p.path)
        return len(hits)==1 and hits[0]==sku
    if host in ['mcmaster.com','www.mcmaster.com']:
        hit=re.fullmatch(r'/([0-9]+[A-Za-z][A-Za-z0-9]+)/?',p.path)
        return bool(hit) and hit[1].lower()==sku.lower()
    return False
def normalize_dimension(k):
    k=k.lower().replace('_mm','').replace('bearing_','').replace('screw_','').replace('pin_','').replace('insert_','')
    return {'bore':'bore','bore_diameter':'bore','id':'bore','inner_diameter':'bore','outer_diameter':'od','outside_diameter':'od','od':'od','width':'width','length':'length','overall_length':'length','overall_countersunk_length':'length','installed_length':'length','diameter':'diameter','thread_diameter':'diameter','nominal_thread_diameter':'diameter','head_diameter':'head_diameter','head_height':'head_height','prepared_hole':'prepared_hole','sti_hole_diameter':'prepared_hole','prepared_sti_hole':'prepared_hole'}.get(k,k)
def prepared_hole(occurrence, measured_fits):
    """Read actual receiver measurements, never a declared CAD diameter.

    A product's prepared-hole dimension is an installed-interface property, not
    a dimension of the purchased insert solid. Ambiguous/missing receivers stay
    missing evidence; STI process/installation validity is assessed separately.
    """
    candidates=[]
    for row in measured_fits:
        submitted=row.get('submitted',{})
        if row.get('error') or submitted.get('shaft_occurrence')!=occurrence:continue
        hole=row.get('hole_face',{});shaft=row.get('shaft_face',{})
        diameter=row.get('hole_diameter_mm')
        if (hole.get('orientation')!='Reversed' or shaft.get('orientation')!='Forward'
            or not submitted.get('hole_occurrence') or row.get('seat_land_mm',0)<=0
            or not isinstance(diameter,(int,float)) or not math.isfinite(diameter) or diameter<=0):continue
        candidates.append({'interface_id':row['interface_id'],'receiver':submitted['hole_occurrence'],
                           'hole_face':hole.get('face'),'shaft_face':shaft.get('face'),
                           'diameter_mm':diameter})
    receivers={(r['receiver'],r['hole_face']) for r in candidates}
    if len(receivers)!=1 or not candidates or max(r['diameter_mm'] for r in candidates)-min(r['diameter_mm'] for r in candidates)>1e-7:
        return None,{'reason':'Unique measured receiving hole unavailable','candidates':candidates}
    return candidates[0]['diameter_mm'],{'reason':'Actual receiving-hole CAD measurement','candidates':candidates}
def evaluate(source,run,man,rs,inventory,catalog_dir):
    parts={p['instance_id']:p for p in inventory['parts']};meta={r['instance_id']:r for r in man['instances']};bom={r['instance_id']:r for r in csv.DictReader((source/'bom.csv').open())};rows=load_purchase_rows(source/'purchase_bom.csv',parts);required={id for id,r in bom.items()if r['kind']not in ['printed','supplied_motor']};catfile=catalog_dir/'workspace/catalog.json';cat=read(catfile)['products']if catfile.exists() else[];covered=[];result=[]
    # External mounting screws are purchased analysis tooling. They remain out
    # of the design BOM/geometry/mass, but use the same explicit purchase table.
    fixture_file=run/'cad/fixture_inventory.json'
    fixture_record=read(fixture_file) if fixture_file.exists() else {}
    fixtures={p['fixture_id']:p for p in fixture_record.get('parts',[])} if fixture_record.get('status')=='PASS' else {}
    plan_file=source/'assembly_plan.json';plan=read(plan_file) if plan_file.exists() else {}
    mounts=plan.get('external_mounts',[])
    external_ids={r['screw'] for r in mounts if isinstance(r,dict) and isinstance(r.get('screw'),str)} if isinstance(mounts,list) else set()
    external_ids-=set(bom)  # Identity overlap is rejected by mounting/fixture validation.
    required|=external_ids
    for identity in external_ids:
        if identity in fixtures:
            parts[identity]=dict(fixtures[identity],instance_id=identity)
            meta[identity]=dict(roles=['EXTERNAL_MOUNTING_SCREW'])
    fit_path=run/'cad/fits.json';measured_fits=read(fit_path) if fit_path.is_file() else []
    for r in rows:
        if r['supplier']=='supplied':continue
        if r['format_errors']:
            result.append(dict(item_id=r.get('item_id'),source_row=r['source_row'],source_url=r.get('source_url'),tests=[],**finding(False,'Purchase table row '+str(r['source_row'])+': '+'; '.join(r['format_errors']),errors=r['format_errors'])))
            continue
        ids=[i.strip()for i in r['occurrence_ids'].split(';')if i.strip()];covered+=ids;unitgroups=[];remaining=set(ids)
        for b in rs['bearings']:
            if set(b['solids'])<=remaining:unitgroups.append(b['solids']);remaining-=set(b['solids'])
        unitgroups += [[id]for id in sorted(remaining)];tests=[]
        tests.append(finding(len(unitgroups)==int(r['quantity'])and len(set(ids))==len(ids),'Purchased physical-unit count and CAD occurrence grouping'))
        tests.append(finding(exact_url(r['source_url'],r['sku']),'Exact permitted-supplier product URL and selected SKU'))
        tests.append(finding(bool(ids) and all(id in parts and (id in external_ids or bom.get(id,{}).get('source_url')==r['source_url'])for id in ids),'Every design BOM or external mounting occurrence links the selected product'))
        from catalog_transport.catalog_requests import response_matches
        bound_candidates=[v for v in cat if response_matches(r,v)]
        candidates=[v for v in cat if v.get('source_url')==r['source_url'] and v.get('sku')==r['sku'] and matches_product(r,v)]
        c=candidates[0] if len(candidates)==1 else None
        dimensions={};valid_evidence=[]
        if c:
            for ev in c.get('evidence',[]):
                file=ev.get('file','');p=(catalog_dir/'workspace'/file.removeprefix('/workspace/')).resolve()
                if not p.is_relative_to((catalog_dir/'workspace').resolve()):continue
                if p.is_file()and sha(p)==ev.get('sha256')and ev.get('quote','')and ev['quote']in p.read_text(errors='replace')and ev.get('url')==r['source_url']:valid_evidence.append(ev)
            keys={normalize_dimension(e['dimension'])for e in valid_evidence}
            dimensions={normalize_dimension(k):v for k,v in c.get('dimensions_mm',{}).items()if normalize_dimension(k)in keys and isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0}
            if not c.get('identity_verified') or (r.get('variant') and not any(e.get('dimension')=='selected_variant' for e in valid_evidence)):
                dimensions={}  # Unverified selection cannot establish a physical CAD mismatch.
        tests.append(finding(bool(c and c.get('identity_verified')and valid_evidence),'Independently retrieved, hash-checked exact-product evidence'))
        tests.append(finding(bool(c and c.get('sku')==r['sku'] and
            (not r.get('variant') or matches_product(r,c) and
             any(e.get('dimension')=='selected_variant' for e in valid_evidence))),
            'Exact purchased SKU and selected variant must match retrieved evidence'))
        dimensional=[]
        for unit in unitgroups:
            if any(id not in parts for id in unit):continue
            ps=[parts[id]for id in unit];sample=meta[unit[0]];roles=sample.get('roles',[]);expected={};mandatory=[];prepared_evidence=None
            if 'EXTERNAL_MOUNTING_SCREW'in roles:
                measured=ps[0].get('countersunk_dimensions',{})
                expected=measured.get('dimensions_mm',{}) if measured.get('status')=='PASS' else {}
                mandatory=['diameter','length','head_diameter','head_height']
            elif 'BEARING'in roles:
                b=next((b for b in rs['bearings']if set(b['solids'])==set(unit)),None)
                if b:
                    inn=parts[b['inner_ring']['instance']].get('turned_dimensions',{});outer=parts[b['outer_ring']['instance']].get('turned_dimensions',{})
                    inner_dims=inn.get('dimensions_mm',{}) if inn.get('status')=='PASS' else {}
                    outer_dims=outer.get('dimensions_mm',{}) if outer.get('status')=='PASS' else {}
                    expected={'bore':inner_dims.get('bore'),'od':outer_dims.get('od'),'width':outer_dims.get('width')};mandatory=list(expected)
                else:mandatory=['bore','od','width']
            else:
                p=ps[0]
                if 'SHAFT'in roles:
                    measured=p.get('turned_dimensions',{});dims=measured.get('dimensions_mm',{}) if measured.get('status')=='PASS' else {}
                    expected={'diameter':dims.get('od'),'length':dims.get('width')};mandatory=list(expected)
                elif 'FASTENER'in roles:
                    measured=p.get('countersunk_dimensions',{})
                    expected=measured.get('dimensions_mm',{}) if measured.get('status')=='PASS' else {}
                    mandatory=['diameter','length','head_diameter','head_height']
                elif 'INSERT'in roles:
                    from insert_dimensions import installed_length
                    length=installed_length(p,float(sample.get('nominal_thread','M0')[1:]))
                    actual_hole,prepared_evidence=prepared_hole(unit[0],measured_fits)
                    expected={'diameter':float(sample.get('nominal_thread','M0')[1:]),'length':length,'prepared_hole':actual_hole};mandatory=['diameter','length','prepared_hole']
                else:mandatory=['unsupported_catalog_type']
            for key in mandatory:
                if key=='prepared_hole':
                    from insert_dimensions import compare
                    dimensional.append(dict(unit=unit,**compare(unit[0],measured_fits,dimensions,expected[key],prepared_evidence)))
                    continue
                value=dimensions.get(key);cad=expected.get(key)
                ok=value is not None and cad is not None and abs(cad-value)<=.05
                reason='Catalog dimension missing'if value is None else'Measured CAD dimension unavailable for the supported representation'if cad is None else'CAD versus selected catalog dimension'
                record=dict(unit=unit,dimension=key,cad_mm=cad,catalog_mm=value,**finding(ok,reason,value is not None and cad is not None and abs(cad-value)>.05))
                if key=='prepared_hole':record['receiver_measurement']=prepared_evidence
                dimensional.append(record)
        tests.extend(dimensional)
        result.append(dict(item_id=r['item_id'],source_url=r['source_url'],sku=r['sku'],quantity=int(r['quantity']),unit_groups=unitgroups,**finding(all(t['status']=='PASS'for t in tests),'Programmatic purchase BOM and dimensional correspondence',any(t['finding_code']=='demonstrated_failure'for t in tests)),tests=tests,retrieved_evidence=valid_evidence,interpretation=c,source_diagnostics={k:c.get(k) for k in ('retrieval_status','missing_fields','limitations','selection_explanation')} if c else {'retrieval_status':'no_unique_bound_selection','limitations':['No unique request-matching selection with verified source evidence'],'bound_response_diagnostics':[{k:v.get(k) for k in ('selected_variant','selection_matches_request','selection_explanation','retrieval_status','missing_fields','limitations')} for v in bound_candidates]}))
    coverage=set(covered)==required and len(covered)==len(set(covered))
    return dict(method='linked-design-and-tooling-purchase-bom-v2',external_tooling_occurrences=sorted(external_ids),**finding(coverage and all(r['status']=='PASS'for r in result),'Exact catalog sources, selected dimensions and once-only physical-unit coverage',any(r['finding_code']=='demonstrated_failure'for r in result)),complete_occurrence_coverage=coverage,missing=sorted(required-set(covered)),extra=sorted(set(covered)-required),items=result,limitations=['Missing web evidence is not proof of unavailability','A catalog interpretation is accepted only with preserved matching quotes/hashes; live stock and delivery are not certified'])
