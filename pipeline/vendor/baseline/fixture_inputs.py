"""Hash-bound temporary tooling geometry and optional nominal material model.

Version 1 remains geometry-only; version 2 requires a fixed-rule material per
body. Neither version establishes grounding, attachment, strength or handling.
"""
import hashlib,re
from pathlib import Path
from common import read,sha,write,finding,DENSITIES


def validate(source,design_ids):
    source=Path(source).resolve();manifest=source/'assembly_fixtures.json';step=source/'assembly_fixtures.step'
    if not manifest.exists() and not step.exists():return None
    for file in [manifest,step,source/'assembly.step']:
        if not file.is_file() or file.resolve().parent!=source:
            raise ValueError('Fixture inputs must be regular files inside the frozen submission directory')
    doc=read(manifest)
    if set(doc)!={'schema_version','units','assembly_step_sha256','fixture_step_sha256','fixtures'}:
        raise ValueError('Fixture manifest has missing or unsupported fields; grounding declarations are not accepted')
    if not isinstance(doc['schema_version'],int) or doc['schema_version'] not in [1,2] or isinstance(doc['schema_version'],bool) or doc['units']!='mm':
        raise ValueError('Unsupported fixture contract version or units')
    for field,file in [('assembly_step_sha256',source/'assembly.step'),('fixture_step_sha256',step)]:
        if not isinstance(doc[field],str) or not re.fullmatch('[0-9a-f]{64}',doc[field]) or doc[field]!=sha(file):
            raise ValueError('Fixture contract hash differs from frozen '+file.name)
    rows=doc['fixtures']
    if not isinstance(rows,list) or not 1<=len(rows)<=48:raise ValueError('Fixture contract requires 1 to 48 tooling occurrences')
    identities=set();labels=set()
    for row in rows:
        fields={'fixture_id','step_label'}|({'material'} if doc['schema_version']==2 else set())
        if not isinstance(row,dict) or set(row)!=fields:
            raise ValueError('Fixture rows must match the versioned identity/material fields; declarations cannot establish grounding or holding')
        if doc['schema_version']==2 and (not isinstance(row['material'],str) or row['material'] not in DENSITIES):
            raise ValueError('Fixture material must use a fixed benchmark material; submitted density or mass is not accepted')
        identity,label=row['fixture_id'],row['step_label']
        if any(not isinstance(x,str) or not x or len(x)>200 for x in [identity,label]):
            raise ValueError('Fixture identity and STEP label must be nonempty bounded strings')
        if identity in identities or identity in design_ids or label in labels:
            raise ValueError('Fixture identities/STEP labels must be unique and disjoint from design identities')
        identities.add(identity);labels.add(label)
    return doc


def load(source,out,design_ids):
    out=Path(out)
    try:
        doc=validate(source,design_ids)
        if doc is None:
            return {},dict(**finding(True,'No separate temporary fixture CAD submitted'),parts=[],submitted=False)
        import FreeCAD as A
        from cad import objects,box,volume_centroid
        from countersunk_dimensions import measure as measure_countersunk
        existing=set(A.listDocuments())
        try:shapes=objects(Path(source)/'assembly_fixtures.step')
        finally:
            for name in set(A.listDocuments())-existing:A.closeDocument(name)
        declared={r['step_label'] for r in doc['fixtures']}
        if set(shapes)!=declared:raise ValueError('Fixture STEP occurrence inventory differs from fixture manifest')
        result={};records=[];(out/'fixtures').mkdir(parents=True,exist_ok=True)
        for row in doc['fixtures']:
            identity=row['fixture_id'];shape=shapes[row['step_label']]
            # Labels never become filesystem paths; retain the identity in JSON.
            filename=hashlib.sha256(identity.encode()).hexdigest()+'.brep'
            shape.exportBrep(str(out/'fixtures'/filename));result[identity]=shape
            records.append(dict(fixture_id=identity,step_label=row['step_label'],brep_file=filename,
                                brep_sha256=sha(out/'fixtures'/filename),volume_mm3=shape.Volume,
                                center_mm=list(volume_centroid(shape)),bbox_mm=box(shape),
                                countersunk_dimensions=measure_countersunk(shape)))
            if doc['schema_version']==2:
                records[-1].update(material=row['material'],nominal_mass_g=shape.Volume*DENSITIES[row['material']])
        return result,dict(**finding(True,'Separate fixture STEP identities and geometry are hash-bound to the frozen design'),
                           submitted=True,schema_version=doc['schema_version'],parts=records,input_hashes={f:sha(Path(source)/f) for f in ['assembly_fixtures.json','assembly_fixtures.step','assembly.step']},
                           scope='Measured geometry and declared nominal material only. Fixed material properties are benchmark assumptions, not measured physical material identity. No fixture attachment, strength, holding or operation validity is inferred.')
    except (ValueError,TypeError,KeyError,OSError) as error:
        return {},dict(**finding(False,str(error)),submitted=True,parts=[])


def restore(out):
    import Part
    out=Path(out);record=read(out/'fixture_inventory.json');shapes={}
    if record['status']!='PASS':return shapes,record
    for row in record['parts']:
        file=out/'fixtures'/row['brep_file']
        if file.resolve().parent!=(out/'fixtures').resolve() or sha(file)!=row['brep_sha256']:
            raise ValueError('Cached fixture geometry failed its binding')
        shape=Part.Shape();shape.read(str(file));shapes[row['fixture_id']]=shape
    return shapes,record


def materials(record):
    """Return the validated material intent, never user-supplied mass or density."""
    if record.get('status')!='PASS' or record.get('schema_version')!=2:return {}
    rows=record.get('parts',[])
    if any(not isinstance(r.get('material'),str) or r['material'] not in DENSITIES for r in rows):return {}
    values={r['fixture_id']:r['material'] for r in rows}
    return values if len(values)==len(rows) else {}
