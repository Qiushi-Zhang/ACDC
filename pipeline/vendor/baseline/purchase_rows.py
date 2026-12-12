"""Lossless purchase-table aliases; no inferred product identity or dimensions."""
import csv,re
from urllib.parse import urlsplit

COLUMNS=('item_id','description','supplier','sku','variant','quantity','occurrence_ids','source_url','source_evidence')

ALIASES={'item_id':'part_id','sku':'sku_or_asin','source_url':'exact_link','quantity':'units_needed'}
def load(path,known_ids=()):
    rows=[]
    with path.open(newline='') as stream: raw_rows=list(csv.DictReader(stream))
    for index,raw in enumerate(raw_rows,2):
        row={k:(v or '') for k,v in raw.items() if k is not None};errors=[]
        if None in raw or any(v is None for v in raw.values()):errors.append('CSV field count differs from header')
        for key,alias in ALIASES.items():
            if row.get(key) and row.get(alias) and row[key]!=row[alias]:errors.append('Conflicting '+key+'/'+alias)
            row[key]=row.get(key) or row.get(alias) or ''
        for key in ['item_id','quantity','occurrence_ids']+([] if row.get('supplier')=='supplied' else ['sku','source_url']):
            if not row.get(key):errors.append('Missing '+key)
        q=row.get('quantity','')
        if not re.fullmatch(r'[1-9][0-9]*',q):errors.append('Quantity must be a positive integer physical-unit count')
        # Pack counts never replace the number of physical units installed.
        row['quantity']=int(q) if re.fullmatch(r'[1-9][0-9]*',q) else 0
        raw_ids=row.get('occurrence_ids','').strip()
        row['occurrence_list']=([raw_ids] if raw_ids in known_ids else
            [x.strip() for x in raw_ids.split(';') if x.strip()] if ';' in raw_ids else raw_ids.split())
        row['occurrence_ids']=';'.join(row['occurrence_list'])
        host=(urlsplit(row.get('source_url','')).hostname or '').lower()
        row['supplier']=row.get('supplier') or ({'amazon.com':'amazon','www.amazon.com':'amazon','mcmaster.com':'mcmaster','www.mcmaster.com':'mcmaster'}.get(host,''))
        row.setdefault('variant','');row.setdefault('description','')
        row['format_errors']=errors;row['source_row']=index
        rows.append(row)
    return rows

def products(rows):
    out={}
    for row in rows:
        if row['supplier']=='supplied' or row['format_errors']:continue
        p={k:row.get(k,'') for k in ['description','supplier','sku','variant','source_url']}
        # Only the submitted identity; ambiguous/search URLs remain for the checker.
        key=(p['source_url'],p['sku'],p['variant']);out[key]=p
    return list(out.values())


def canonical_errors(path,known_ids=()):
    """Same row reader, with canonical header/delimiter checks before acceptance."""
    errors=[]
    with path.open(newline='') as stream:
        reader=csv.DictReader(stream);headers=reader.fieldnames or []
        missing=[k for k in COLUMNS if k not in headers]
        if missing:errors.append('purchase_bom.csv: required columns '+','.join(COLUMNS)+'; missing '+','.join(missing))
        if len(headers)!=len(set(headers)):errors.append('purchase_bom.csv: duplicate column names')
        raw_rows=list(reader)
    for raw,row in zip(raw_rows,load(path,known_ids)):
        prefix='purchase_bom.csv row '+str(row['source_row'])+': '
        errors.extend(prefix+e for e in row['format_errors'])
        if None in raw or any(v is None for v in raw.values()):errors.append(prefix+'CSV field count differs from header')
        ids=[x.strip() for x in (raw.get('occurrence_ids') or '').split(';') if x.strip()]
        if known_ids and any(x not in known_ids for x in ids):errors.append(prefix+'occurrence_ids must use exact manifest IDs separated by semicolons, e.g. a;b')
    return errors
