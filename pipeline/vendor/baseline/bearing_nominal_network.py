"""Portable nominal body/connection constraint calculation, no CAD or LLM.

Inputs are evaluator-verified connections, not raw designer labels. Fixed edges
are condensed; all other constraints are assembled in one global twist matrix.
Axes and placements are arbitrary. Floating seats remain separate bodies.
"""
import numpy as np

DOFS=('tx','ty','tz','rx','ry','rz')
BEARING_LOCKS={
    'radial':('tx','ty'),
    'single_row_deep_groove':('tx','ty','tz'),
    'double_row_angular_contact':('tx','ty','tz','rx','ry'),
    'four_point_contact':('tx','ty','tz','rx','ry'),
    'crossed_roller':('tx','ty','tz','rx','ry'),
    'motor_internal':('tx','ty','tz','rx','ry'),
}

def vec(v):
    a=np.asarray(v,dtype=float)
    if a.shape!=(3,) or not np.isfinite(a).all():raise ValueError('Finite 3-vector required')
    return a

def basis(axis,x_axis=None):
    z=vec(axis)
    if abs(np.linalg.norm(z)-1)>1e-7:raise ValueError('Unit axis required')
    if x_axis is None:
        x=np.cross(z,np.eye(3)[np.argmin(abs(z))]);x/=np.linalg.norm(x)
    else:
        x=vec(x_axis)
        if abs(np.linalg.norm(x)-1)>1e-7 or abs(x@z)>1e-7:raise ValueError('Orthogonal unit x_axis required')
    return (x,np.cross(z,x),z)

def analyze(bodies,grounded,connections,queries,group_members=None,attachments=None):
    if not bodies or not queries:raise ValueError('Nonempty bodies and intended joints required')
    origins={k:vec(v) for k,v in bodies.items()};grounded=set(grounded)
    if not grounded or not grounded<=origins.keys():raise ValueError('Known grounded bodies required')
    parent={k:k for k in origins}
    def find(a):
        while parent[a]!=a:parent[a]=parent[parent[a]];a=parent[a]
        return a
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    seen=set()
    for c in connections:
        if c['id'] in seen or c['a']==c['b'] or not {c['a'],c['b']}<=origins.keys():raise ValueError('Invalid/duplicate connection identity')
        seen.add(c['id']);basis(c['axis'],c.get('x_axis'));vec(c['point_mm'])
        if len(set(c['locked_dofs']))!=len(c['locked_dofs']) or not set(c['locked_dofs'])<=set(DOFS):raise ValueError('Invalid constraint directions')
        if set(c['locked_dofs'])==set(DOFS):union(c['a'],c['b'])
    groups={}
    for name in origins:groups.setdefault(find(name),[]).append(name)
    centers={k:np.mean([origins[n] for n in names],axis=0) for k,names in groups.items()}
    order=sorted(groups);idx={n:6*i for i,n in enumerate(order)};size=6*len(order)
    reference=next(iter(centers.values()))
    points=[vec(c['point_mm']) for c in connections]+[vec(q['point_mm']) for q in queries]
    scale=max([1.]+[float(np.linalg.norm(p-reference)) for p in points+list(centers.values())])
    def row(a,b,direction,point,angular=False):
        out=np.zeros(size)
        for name,sign in [(find(a),1),(find(b),-1)]:
            k=idx[name]
            if angular:out[k+3:k+6]+=sign*direction
            else:
                out[k:k+3]+=sign*direction
                out[k+3:k+6]+=sign*np.cross((point-centers[name])/scale,direction)
        return out
    rows=[];graph={n:set() for n in order}
    for c in connections:
        a,b=find(c['a']),find(c['b']);graph[a].add(b);graph[b].add(a)
        if a==b:continue
        dirs=basis(c['axis'],c.get('x_axis'));p=vec(c['point_mm'])
        for dof in c['locked_dofs']:
            i=DOFS.index(dof);rows.append(row(c['a'],c['b'],dirs[i%3],p,i>=3))
    anchors={find(n) for n in grounded}
    for n in sorted(anchors):
        for i in range(6):
            r=np.zeros(size);r[idx[n]+i]=1;rows.append(r)
    matrix=np.asarray(rows).reshape((-1,size))
    _,sv,vh=np.linalg.svd(matrix,full_matrices=True);rank=int(np.count_nonzero(sv>1e-9));null=vh[rank:].T
    reachable=set(anchors);pending=list(anchors)
    while pending:
        for n in graph[pending.pop()]-reachable:reachable.add(n);pending.append(n)
    result=[];query_ids=set()
    for q in queries:
        if q['id'] in query_ids or not {q['a'],q['b']}<=origins.keys():raise ValueError('Invalid intended joint')
        query_ids.add(q['id']);dirs=basis(q['axis'],q.get('x_axis'));p=vec(q['point_mm'])
        residuals={d:float(np.linalg.norm(row(q['a'],q['b'],dirs[i%3],p,i>=3)@null)) for i,d in enumerate(DOFS)}
        unwanted=[d for d in DOFS[:5] if residuals[d]>1e-8];spin=residuals['rz']>1e-8
        connected=find(q['a']) in reachable and find(q['b']) in reachable
        result.append(dict(joint_id=q['id'],status='PASS' if not unwanted and spin and connected else 'FAIL',
            unwanted_dofs=unwanted,axial_motion_free='tz' in unwanted,intended_rotation_available=spin,
            support_connected_to_ground=connected,motion_residuals=residuals,body_a=q['a'],body_b=q['b']))
    body_results=[]
    for gid,members in (group_members or {}).items():
        if not members:raise ValueError('Empty body group')
        a=members[0];bad=[]
        for b in members[1:]:
            if a not in origins or b not in origins:raise ValueError('Unknown group body')
            p=origins[a]
            if any(np.linalg.norm(row(a,b,np.eye(3)[i%3],p,i>=3)@null)>1e-8 for i in range(6)):bad.append(b)
        body_results.append(dict(group_id=gid,status='FAIL' if bad else 'PASS',unattached_members=bad))
    ring_results=[]
    for q in attachments or []:
        dirs=basis(q['axis']);p=vec(q['point_mm']);allowed=set(q['allowed_free_dofs'])
        if not allowed<={'tz'}:raise ValueError('Ring seats may float axially, not bypass bearing rotation')
        residuals={d:float(np.linalg.norm(row(q['a'],q['b'],dirs[i%3],p,i>=3)@null)) for i,d in enumerate(DOFS)}
        unwanted=[d for d in DOFS if d not in allowed and residuals[d]>1e-8]
        ring_results.append(dict(instance=q['a'],owner_representative=q['b'],status='FAIL' if unwanted else 'PASS',
                                 allowed_free_dofs=sorted(allowed),unwanted_dofs=unwanted,motion_residuals=residuals))
    return dict(method='global-nominal-bearing-constraint-network-v2',
        status='PASS' if all(x['status']=='PASS' for x in result+body_results+ring_results) and len(reachable)==len(order) else 'FAIL',
        joints=result,body_groups=body_results,ring_ownership=ring_results,rank=rank,free_dof=size-rank,condensed_body_count=len(order),
        fixed_components=groups,disconnected_components=sorted(set(order)-reachable),matrix=matrix.tolist(),
        singular_values=sv.tolist(),length_scale_mm=scale,
        scope='Infinitesimal nominal rigid-body support. No fit capacity, friction, strength, installation or full-cycle collision certificate.')
