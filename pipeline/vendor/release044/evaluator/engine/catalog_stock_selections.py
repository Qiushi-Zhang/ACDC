"""Prepare untrusted selection context, never supplier facts or a verdict.

Only fixed submission filenames are read. Product variant strings cannot request
arbitrary files. Explicit unit membership bounds which schedule rows are included.
"""
import csv
import hashlib
import io
import json
from pathlib import Path


def selection_context(source, product):
    root = Path(source).resolve()
    hashes = {}

    def read(name, csv_file=False):
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError('Selection context path escapes submission')
        if not path.is_file():
            return None
        raw = path.read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return list(csv.DictReader(io.StringIO(raw.decode()))) if csv_file else json.loads(raw)

    grouped = read('purchase_unit_groups.json')
    if not isinstance(grouped, dict) or not isinstance(grouped.get('units'), list):
        raise ValueError('Selection context requires explicit purchased-unit groups')
    units = [u for u in grouped['units'] if u.get('item_id') == product['item_id']]
    seen_ids, seen_members = set(), set()
    requested = []
    for unit in units:
        ident, members = unit['id'], unit['members']
        if not isinstance(ident, str) or not ident or ident in seen_ids:
            raise ValueError('Ambiguous requested unit identity')
        if not isinstance(members, list) or not members or any(not isinstance(m, str) or not m for m in members):
            raise ValueError('Invalid explicit unit members')
        if len(set(members)) != len(members) or seen_members.intersection(members):
            raise ValueError('Ambiguous requested unit ownership')
        seen_ids.add(ident); seen_members.update(members)
        requested.append(dict(unit_id=ident, kind=unit['kind'], members=list(members)))
    rows = read('screw_schedule.csv', csv_file=True)
    selected_rows = []
    seen_schedule = set()
    for row in rows or []:
        ident = row.get('instance_id')
        if ident not in seen_members:
            continue
        if ident in seen_schedule:
            raise ValueError('Ambiguous screw schedule instance')
        seen_schedule.add(ident)
        selected_rows.append(dict(row))
    screw_members = {m for u in requested if u['kind'] == 'screw' for m in u['members']}
    # These canonical full-format declarations are selection context only.
    # Keep them separate from stock-length/shortening declarations: installed
    # geometry never establishes what a supplier sells.
    installed = []
    seen_installed = set()
    structural = read('structural_interfaces.json') or {}
    external = read('external_mounting.json') or {}
    collections = [('structural_interfaces.json', structural.get('installed_screws', []))]
    collections += [('external_mounting.json/groups/'+str(i), g.get('interfaces', {}).get('installed_screws', []))
                    for i, g in enumerate(external.get('groups', []))]
    for origin, records in collections:
        for row in records:
            ident = row.get('id')
            if ident not in screw_members:
                continue
            if ident in seen_installed:
                raise ValueError('Ambiguous canonical installed screw identity')
            if row.get('head', {}).get('screw') != ident:
                raise ValueError('Canonical screw head ownership mismatch')
            for face in (row.get('head', {}).get('shank_face'), row.get('head', {}).get('head_face'), row.get('thread', {}).get('screw_face')):
                if not isinstance(face, str) or not face.startswith(ident+':Face'):
                    raise ValueError('Canonical screw face ownership mismatch')
            seen_installed.add(ident)
            installed.append(dict(instance_id=ident, source_path=origin,
                                  declaration=row))
    return dict(schema='catalog-selection-context-v1',
                authority='UNTRUSTED_DESIGNER_SELECTION_ONLY_NOT_SOURCE_EVIDENCE',
                quantity_semantics='quantity counts individual physical units, not retail packs',
                requested_units=requested, declared_screw_schedule=selected_rows,
                missing_screw_schedule_instances=sorted(screw_members - seen_schedule),
                declared_installed_screws=installed,
                input_sha256=hashes)


def expand_requests(source, product):
    """One helper interpretation per distinct declared stock selection.

    Finished lengths are retained as context; they are never relabelled as
    supplier stock dimensions. Declaration context is not supplier evidence.
    """
    context = selection_context(source, product)
    schedules = {r['instance_id']:r for r in context['declared_screw_schedule']}
    groups = {}
    for unit in context['requested_units']:
        spec = {'kind':unit['kind']}
        if unit['kind']=='screw':
            records=[schedules.get(n) for n in unit['members']]
            if len(records)!=1 or records[0] is None:
                spec['schedule_missing']=True
            else:
                # Stock-selection fields, not finished part length or fixture use.
                row=records[0]
                spec['declared_stock']={k:row[k] for k in ('thread','stock_length_mm','head_diameter_mm','hex_af_mm','material') if k in row}
        encoded=json.dumps(spec,sort_keys=True,separators=(',',':'))
        key=hashlib.sha256(encoded.encode()).hexdigest()[:16]
        group=groups.setdefault(key,{'selection':spec,'units':[]})
        group['units'].append(unit)
    result=[]
    for key,group in sorted(groups.items()):
        members={m for u in group['units'] for m in u['members']}
        q=dict(product,item_id=product['item_id']+'::'+key,
               source_item_id=product['item_id'],selection_key=key,
               declared_selection=group['selection'])
        c=dict(context,requested_units=group['units'],declared_screw_schedule=[r for r in context['declared_screw_schedule'] if r['instance_id'] in members],
               declared_installed_screws=[r for r in context['declared_installed_screws'] if r['instance_id'] in members])
        result.append(dict(request=q,context=c,unit_ids=[u['unit_id'] for u in group['units']]))
    if not result:raise ValueError('Product has no explicit physical purchased units')
    return result
