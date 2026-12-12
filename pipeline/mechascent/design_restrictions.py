"""Prospective policy admission, separate from physical failure or capability.

Declarations cover the full banned family. CAD recognition additionally catches
renamed/undeclared exact slotted annuli; it is sufficient, not an exhaustive
classifier of arbitrary topology. Unknown geometry never becomes a fake NO.
"""
import hashlib,json,re
POLICY='no-split-ring-retention-v1'

def declared_violations(docs):
    aliases={'split_ring_groove','split_ring','slit_ring','circlip','snap_ring','retaining_ring_split','open_annular_retainer'}
    out=[]
    si=docs.get('structural_interfaces.json',{})
    if not isinstance(si,dict) or not isinstance(si.get('connections',[]),list):return out
    for c in si.get('connections',[]):
        if not isinstance(c,dict):continue
        word=re.sub(r'[^a-z0-9]+','_',str(c.get('mechanism','')).lower()).strip('_')
        if word in aliases:out.append(dict(kind='declared_prohibited_mechanism',connection=c.get('id'),mechanism=c.get('mechanism'),instances=[c.get('a'),c.get('b')]))
    return out

def measured_violations(shapes):
    from reversible_installation import split_ring,Unsupported
    out=[]
    for name,shape in sorted(shapes.items()):
        if len(shape.Solids)!=1 or not shape.isValid():continue  # ordinary CAD admission owns invalid solids
        for f in shape.Faces:
            if type(f.Surface).__name__!='Cylinder':continue
            frame=dict(axis=list(f.Surface.Axis),origin_mm=list(f.Surface.Center))
            try:m=split_ring(shape,frame)
            except Unsupported:continue
            out.append(dict(kind='measured_prohibited_slotted_annulus',instance=name,geometry={k:v for k,v in m.items() if not callable(v)},recognition='Exact original solid symmetric-difference proof; independent of names and declared endpoint order'))
            break
    return out

def rejection(issues):
    return dict(status='REJECTED_INPUT',issues=[dict(policy_id=POLICY,reason='Prohibited split/slit-ring retention or invalid compliance declaration',details=issues,physical_verdict=None)],policy_id=POLICY)

def check(source):
    source=__import__('pathlib').Path(source)
    f=source/'design_policy.json'
    if not f.is_file():return rejection([dict(kind='missing_policy_declaration',file=f.name)])
    try:doc=json.loads(f.read_text())
    except (ValueError,UnicodeError):return rejection([dict(kind='invalid_policy_declaration',file=f.name)])
    if not isinstance(doc,dict) or set(doc)!={'schema_version','assembly_step_sha256','no_split_ring_retention'} or doc.get('schema_version')!=POLICY or doc.get('no_split_ring_retention') is not True:
        return rejection([dict(kind='invalid_or_noncompliant_policy_declaration')])
    step=source/'assembly.step'
    if not step.is_file():return None  # existing required-file admission owns this
    if doc.get('assembly_step_sha256')!=hashlib.sha256(step.read_bytes()).hexdigest():return rejection([dict(kind='policy_step_binding_mismatch')])
    docs={}
    f=source/'structural_interfaces.json'
    if f.is_file():
        try:docs[f.name]=json.loads(f.read_text())
        except (ValueError,UnicodeError):return None  # ordinary schema validation owns malformed input
    issues=declared_violations(docs)
    from cad import objects
    issues.extend(measured_violations(objects(step)))
    return rejection(issues) if issues else None
