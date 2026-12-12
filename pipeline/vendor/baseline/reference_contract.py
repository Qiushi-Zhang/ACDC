"""Shared exact face selection. No nearest-face or declaration-based repair."""
def face_pair(row):
    refs=row.get('face_ids')
    if not isinstance(refs,list) or len(refs)!=2:
        raise ValueError('Exactly two face_ids required: hole occurrence:FaceN and shaft occurrence:FaceN')
    selected={}
    for ref in refs:
        if not isinstance(ref,str):raise ValueError('Face reference must be a string')
        try:owner,index=ref.rsplit(':Face',1);index=int(index)
        except (ValueError,TypeError):raise ValueError('Expected occurrence:FaceN')
        if index<1 or owner in selected:raise ValueError('Positive face index and distinct owners required')
        selected[owner]=index
    if set(selected)!={row.get('hole_occurrence'),row.get('shaft_occurrence')}:
        raise ValueError('Face owners must match hole_occurrence and shaft_occurrence')
    return selected

def errors(man,doc,fits):
    errors=[]
    if not man.get('fixture_face_ids'):errors.append('fixture_face_ids: at least one positive-area planar external mounting face required')
    rows={}
    for r in fits.get('records',[]):
        try:face_pair(r)
        except ValueError as e:errors.append('fit '+str(r.get('id',r.get('interface_id')))+': '+str(e))
        rows[r.get('id',r.get('interface_id'))]=r
    for c in doc.get('connections',[]):
        for fid in c.get('fit_ids',[]):
            r=rows.get(fid)
            if r is not None and not any(set(p)==set(r.get('face_ids',[])) for p in c.get('mating_faces',[])):
                errors.append('connection '+c['id']+': fit '+fid+' face_ids must equal an exact mating_faces pair')
    return errors
