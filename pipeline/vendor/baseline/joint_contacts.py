"""Generate independent surface form-closure evidence from final STEP faces."""
from contact_geometry import measure
from cad import volume_centroid

def audit(connections,shapes):
    results=[]
    for c in connections:
        a,b=c.get('a'),c.get('b');row={'id':c.get('id'),'a':a,'b':b}
        if a not in shapes or b not in shapes or a==b:
            row.update(status='NOT_ESTABLISHED',reason='Missing/distinct endpoint geometry');results.append(row);continue
        pairs=c.get('mating_faces')
        if pairs is None:
            refs=c.get('faces',[]);pairs=[refs]if len(refs)==2 else []
        indices=[]
        try:
            for pair in pairs:
                if len(pair)!=2:raise ValueError('Face pair required')
                owners={}
                for ref in pair:
                    owner,index=ref.rsplit(':Face',1);owners[owner]=int(index)
                if set(owners)!={a,b}:raise ValueError('Face ownership differs from connection endpoints')
                indices.append((owners[a],owners[b]))
            box=shapes[a].BoundBox;scale=max(1,box.DiagonalLength)
            certificate=measure(shapes[a],shapes[b],indices,list(volume_centroid(shapes[a])),scale)
            row.update(certificate)
        except (ValueError,KeyError,IndexError,TypeError)as e:row.update(status='NOT_ESTABLISHED',reason=str(e))
        results.append(row)
    return {'method':'measured-surface-unilateral-form-closure-v2','connections':results,
            'scope':'Positive certificates only for measured positive-area opposing plane/cone/cylinder contacts. No inferred friction/preload/bolt seating. Other mechanisms remain unresolved.'}
