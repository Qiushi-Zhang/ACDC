"""Body equilibrium; explicit wrench freedoms; no hidden stabilizing restraints.
Redundant reactions use disclosed minimum scaled norm, not measured stiffness.
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import lsmr
DOFS=['tx','ty','tz','rx','ry','rz']

def frame(axis,x_axis=None):
    z=np.asarray(axis,float)
    if z.shape!=(3,) or not np.isfinite(z).all() or abs(np.linalg.norm(z)-1)>1e-7: raise ValueError('Unit joint axis required')
    x=np.asarray(x_axis,float) if x_axis is not None else np.eye(3)[np.argmin(abs(z))]
    x=x-z*(x@z)
    if np.linalg.norm(x)<1e-8: raise ValueError('Parallel local axes')
    x/=np.linalg.norm(x); return np.column_stack([x,np.cross(z,x),z])

def solve(origins,connections,external,length_scale_mm=10.):
    names=sorted(origins); index={n:6*i for i,n in enumerate(names)}
    if not names or length_scale_mm<=0: raise ValueError('Bodies and positive reference length required')
    entries=[]; columns=[]; rr=[]; cc=[]; vv=[]
    for edge in sorted(connections,key=lambda c:c['id']):
        a,b=edge['a'],edge.get('b')
        if a not in index or (b is not None and b not in index) or a==b: raise ValueError('Unknown/distinct endpoints required')
        rot=frame(edge['axis'],edge.get('x_axis')); point=np.asarray(edge['point_mm'],float); free=set(edge['free_dofs']); ids=[]
        if not free<=set(DOFS): raise ValueError('Unknown freedoms')
        for k,dof in enumerate(DOFS):
            if dof in free: continue
            col=len(columns); f=np.zeros(3); m=np.zeros(3)
            if k<3: f=rot[:,k]
            else: m=rot[:,k-3]*length_scale_mm
            columns.append((edge['id'],dof,f,m)); ids.append(col)
            for body,sign in [(a,1),(b,-1)]:
                if body is None: continue
                value=np.r_[f,(m+np.cross(point-origins[body],f))/length_scale_mm]*sign
                for component,v in enumerate(value):
                    if v: rr.append(index[body]+component); cc.append(col); vv.append(v)
        entries.append((edge,ids))
    matrix=coo_matrix((vv,(rr,cc)),shape=(6*len(names),len(columns))).tocsr(); target=np.zeros(6*len(names))
    for body in names:
        w=np.asarray(external.get(body,[0]*6),float)
        if w.shape!=(6,) or not np.isfinite(w).all(): raise ValueError('Finite body wrench required')
        target[index[body]:index[body]+6]=-np.r_[w[:3],w[3:]/length_scale_mm]
    x=lsmr(matrix,target,atol=1e-12,btol=1e-12,maxiter=max(100,10*len(columns)))[0] if columns else np.zeros(0)
    residual=matrix@x-target; errors=[]; reactions=[]
    for body in names:
        block=residual[index[body]:index[body]+6]
        if np.linalg.norm(block)>1e-6*max(1,np.linalg.norm(target[index[body]:index[body]+6])):
            errors.append(dict(part_id=body,reason='Joint constraints cannot equilibrate prescribed body load',force_residual_N=block[:3].tolist(),moment_residual_Nmm=(block[3:]*length_scale_mm).tolist()))
    for edge,ids in entries:
        f=sum((x[j]*columns[j][2] for j in ids),np.zeros(3)); m=sum((x[j]*columns[j][3] for j in ids),np.zeros(3))
        reactions.append(dict(connection_id=edge['id'],a=edge['a'],b=edge.get('b'),point_mm=edge['point_mm'],force_on_a_N=f.tolist(),moment_on_a_at_point_Nmm=m.tolist()))
    return dict(status='PASS' if not errors else 'UNRESOLVED',reactions=reactions,missing_evidence=errors,
                relative_residual=float(np.linalg.norm(residual)/max(1,np.linalg.norm(target))),length_scale_mm=length_scale_mm,
                allocation='Minimum norm of joint forces and moments/reference-length; equal nominal scaled compliance, not measured stiffness',
                scope='Conditional rigid static equilibrium; not stress or kinematic stability certification')
