"""Small-strain isotropic C3D4 kernel and exact domain condensation.

Each body retains all its tetrahedron DOFs. Only interface equilibrium is
condensed; this is not a rigid-body load distribution or local-clamp model.
Units: mm, N, MPa. Rotational generalized coordinates are L*theta, L=10 mm.
"""
import numpy as np
from scipy import sparse, linalg
from scipy.sparse.linalg import splu
L=10.

def spd_mumps(K,rhs,posdef=True):
    """Memory-efficient symmetric factorization through installed CasADi/MUMPS.

    This interface consumes the UPPER triangle for symmetric matrices.
    The pinned CasADi 3.8.2 adapter maps posdef=True to MUMPS SYM=2 (general
    symmetric) and False to SYM=1 (SPD), opposite to its option description.
    Always select the general symmetric mode, which covers both our blocks.
    See CasADi mumps_interface.cpp init_mem; tests exercise an indefinite gauge.
    """
    import casadi as ca
    if ca.__version__!='3.8.2':raise RuntimeError('Revalidate the MUMPS adapter for this CasADi version')
    matrix=ca.DM(sparse.triu(K,format='csc'))
    solver=ca.Linsol('elastic_symmetric','mumps',matrix.sparsity(),{'symmetric':True,'posdef':True})
    return np.array(solver.solve(matrix,ca.DM(rhs)))

def cross(r):
    r=np.asarray(r); z=np.zeros(r.shape[:-1]); x,y,v=np.moveaxis(r,-1,0)
    return np.stack([z,-v,y,v,z,-x,-y,x,z],axis=-1).reshape(r.shape[:-1]+(3,3))

def rigid(xyz,center):
    Z=np.zeros((len(xyz),3,6));Z[:,:,:3]=np.eye(3);Z[:,:,3:]=-cross(xyz-np.asarray(center))/L
    return Z.reshape(-1,6)

def projector(xyz,weights,center):
    Z=rigid(xyz,center); w=np.repeat(weights,3); gram=Z.T@(w[:,None]*Z)
    if np.linalg.cond(gram)>1e12: raise ValueError('Rank-deficient interface patch')
    return linalg.solve(gram,Z.T*w,assume_a='pos')

def elasticity(E,nu):
    mu=E/(2*(1+nu));lam=E*nu/((1+nu)*(1-2*nu))
    D=np.zeros((6,6));D[:3,:3]=lam;np.fill_diagonal(D[:3,:3],lam+2*mu);D[3:,3:]=np.eye(3)*mu
    return D

def elements(xyz,tets,E,nu):
    p=xyz[tets]; A=np.concatenate([np.ones((len(tets),4,1)),p],axis=2)
    det=np.linalg.det(A);vol=np.abs(det)/6
    if np.min(vol)<=1e-13:raise ValueError('Degenerate tetrahedron')
    grad=np.linalg.inv(A)[:,1:,:].transpose(0,2,1)
    B=np.zeros((len(tets),6,12))
    for i in range(4):
        gx,gy,gz=grad[:,i,:].T; k=3*i
        B[:,0,k]=gx;B[:,1,k+1]=gy;B[:,2,k+2]=gz
        B[:,3,k]=gy;B[:,3,k+1]=gx
        B[:,4,k]=gz;B[:,4,k+2]=gx
        B[:,5,k+1]=gz;B[:,5,k+2]=gy
    D=elasticity(E,nu); edof=(tets[:,:,None]*3+np.arange(3)).reshape(-1,12)
    return B,D,vol,edof

# Keep element work independent of the full mesh size. The global sparse
# matrix still contains every original DOF and every element contribution.
ELEMENT_BLOCK = 4096

class ElementKernel:
    def __init__(self, xyz, tets, E, nu):
        self.xyz, self.tets, self.E, self.nu = xyz, tets, E, nu
    def blocks(self):
        for begin in range(0, len(self.tets), ELEMENT_BLOCK):
            end = min(begin + ELEMENT_BLOCK, len(self.tets))
            yield begin, end, elements(self.xyz, self.tets[begin:end], self.E, self.nu)


def node_graph(tets, nodes):
    """Exact node adjacency, merged in a balanced tree of small boolean CSR blocks."""
    levels = []
    for begin in range(0, len(tets), 32768):
        block = np.asarray(tets[begin:begin+32768], dtype=np.int32)
        r = np.repeat(block, 4, axis=1).ravel()
        c = np.tile(block, (1, 4)).ravel()
        graph = sparse.coo_matrix((np.ones(len(r), dtype=bool), (r, c)),
                                  shape=(nodes, nodes)).tocsr()
        level = 0
        while level < len(levels) and levels[level] is not None:
            graph = graph + levels[level]
            levels[level] = None
            level += 1
        if level == len(levels): levels.append(graph)
        else: levels[level] = graph
    graph = None
    for item in levels:
        if item is not None: graph = item if graph is None else graph + item
    if graph is None: raise ValueError('Empty tetrahedron mesh')
    graph.sort_indices()
    return graph


def stiffness(xyz,tets,E,nu):
    if xyz.ndim != 2 or xyz.shape[1] != 3 or tets.ndim != 2 or tets.shape[1] != 4:
        raise ValueError('Invalid tetrahedron arrays')
    if not len(tets) or not np.issubdtype(tets.dtype, np.integer) or tets.min() < 0 or tets.max() >= len(xyz):
        raise ValueError('Invalid tetrahedron connectivity')
    if not np.isfinite(xyz).all() or not E > 0 or not -1 < nu < .5:
        raise ValueError('Invalid elastic geometry or material')
    if len(xyz) > np.iinfo(np.int32).max // 3:
        raise ValueError('Mesh exceeds supported sparse index range')
    graph = node_graph(tets, len(xyz))
    degree = np.diff(graph.indptr).astype(np.int64)
    starts = graph.indptr.astype(np.int64)
    # One key per NODE adjacency, instead of 144 triplets per tetrahedron.
    keys = np.repeat(np.arange(len(xyz), dtype=np.int64), degree)
    keys *= len(xyz)
    keys += graph.indices
    nnz = int(graph.nnz) * 9
    index_type = np.int32 if nnz < np.iinfo(np.int32).max else np.int64
    indptr = np.empty(xyz.size + 1, dtype=index_type)
    indptr[:-1] = (starts[:-1,None]*9 + degree[:,None]*3*np.arange(3)).ravel()
    indptr[-1] = nnz
    indices = np.empty(nnz, dtype=index_type)
    values = np.zeros(nnz)
    del graph
    for begin in range(0, len(keys), 65536):
        edge = np.arange(begin, min(begin+65536, len(keys)))
        row, col = np.divmod(keys[edge], len(xyz))
        base = starts[row]*9 + (edge-starts[row])*3
        for a in range(3):
            for b in range(3): indices[base+a*degree[row]*3+b] = 3*col+b
    kernel = ElementKernel(xyz,tets,E,nu)
    for begin,end,(B,D,vol,edof) in kernel.blocks():
        ke = np.einsum('eki,kl,elj,e->eij',B,D,B,vol,optimize=True)
        block = tets[begin:end]
        row = np.repeat(block,4,axis=1).ravel()
        col = np.tile(block,(1,4)).ravel()
        wanted = row.astype(np.int64)*len(xyz)+col
        edge = np.searchsorted(keys,wanted)
        if np.any(edge >= len(keys)) or not np.array_equal(keys[edge],wanted):
            raise ArithmeticError('Stiffness adjacency coverage mismatch')
        base = starts[row]*9+(edge-starts[row])*3
        local = ke.reshape(-1,4,3,4,3).transpose(0,1,3,2,4).reshape(-1,3,3)
        for a in range(3):
            for b in range(3): np.add.at(values,base+a*degree[row]*3+b,local[:,a,b])
    del keys,degree,starts,B,D,vol,edof,ke,local
    K = sparse.csr_matrix((values,indices,indptr),shape=(xyz.size,xyz.size)).tocsc()
    return K,kernel

def local_response(xyz,tets,material,C,fixed):
    """Return exact elastic compliance on active interface rows and body modes.

    Free bodies use a six-DOF rigid gauge. This gauge disappears in assembly:
    their six independent rigid motions are solved in the global saddle system.
    The gauge is NOT a physical clamp.
    """
    K,kernel=stiffness(xyz,tets,material['E'],material['nu'])
    # Stress recovery is a separate pass; do not retain element B matrices
    # during sparse factorization of a large subdomain.
    del kernel
    free=np.setdiff1d(np.arange(xyz.size),fixed)
    if len(fixed):
        # The restrained elasticity block is SPD. Symmetric minimum-degree
        # ordering avoids the excessive fill of general unsymmetric COLAMD.
        X=np.zeros((xyz.size,C.shape[0]))
        if not C.shape[0]:pass
        elif len(free)>40000:X[free]=spd_mumps(K[free][:,free],C[:,free].T.toarray())
        else:
            solver=splu(K[free][:,free],permc_spec='MMD_AT_PLUS_A',diag_pivot_thresh=0.,options={'SymmetricMode':True})
            X[free]=solver.solve(np.asarray(C[:,free].T.toarray()))
        Z=np.zeros((xyz.size,0));gauge=None
    else:
        center=xyz.mean(axis=0);Z=rigid(xyz,center)
        # Orthonormal gauge is numerically better conditioned than point pins.
        Q=np.linalg.qr(Z,mode='reduced')[0].T
        gauge=Q
        A=sparse.bmat([[K,sparse.csc_matrix(Q.T)],[sparse.csc_matrix(Q),None]],format='csc')
        rhs=np.zeros((xyz.size+6,C.shape[0]));rhs[:xyz.size]=C.T.toarray()
        if not C.shape[0]:X=np.zeros((xyz.size,0))
        elif xyz.size>40000:X=spd_mumps(A,rhs,posdef=False)[:xyz.size]
        else:
            solver=splu(A);X=solver.solve(rhs)[:xyz.size]
    if not np.isfinite(X).all():raise ValueError('Nonfinite component compliance')
    if not valid_response(xyz,K,C,fixed,X,Z):raise ValueError('Component solver failed response equilibrium or gauge validation')
    S=np.asarray(C@X); G=np.asarray(C@Z)
    sym=float(np.max(np.abs(S-S.T))/max(1e-15,np.max(np.abs(S)))) if S.size else 0.
    if sym>1e-6:raise ValueError('Nonsymmetric condensed compliance')
    return X,Z,(S+S.T)/2,G,K,None

def stress_block(kernel,u):
    B,D,vol,edof=kernel
    strain=np.einsum('eij,ej->ei',B,u[edof]); s=strain@D.T
    tensor=np.zeros((len(s),3,3));tensor[:,0,0]=s[:,0];tensor[:,1,1]=s[:,1];tensor[:,2,2]=s[:,2]
    tensor[:,0,1]=tensor[:,1,0]=s[:,3];tensor[:,0,2]=tensor[:,2,0]=s[:,4];tensor[:,1,2]=tensor[:,2,1]=s[:,5]
    p=np.linalg.eigvalsh(tensor)
    vm=np.sqrt(((p[:,2]-p[:,1])**2+(p[:,1]-p[:,0])**2+(p[:,2]-p[:,0])**2)/2)
    return s,p,vm


def stress(kernel,u):
    if not isinstance(kernel, ElementKernel): return stress_block(kernel,u)
    n=len(kernel.tets); s=np.empty((n,6));p=np.empty((n,3));vm=np.empty(n)
    for begin,end,block in kernel.blocks(): s[begin:end],p[begin:end],vm[begin:end]=stress_block(block,u)
    return s,p,vm


def rigid_stress_residual(kernel, rigid_modes):
    worst=0.
    for begin,end,(B,D,vol,edof) in kernel.blocks():
        strains=np.einsum('eij,ejk->eik',B,rigid_modes[edof])
        worst=max(worst,float(np.max(np.abs(np.einsum('ij,ejk->eik',D,strains)))))
    return worst

def utilization(p,vm,material):
    if 'von_mises' in material:return vm/material['von_mises']
    return np.maximum.reduce([np.maximum(p[:,2],0)/material['tension'],
      np.maximum(-p[:,0],0)/material['compression'],(p[:,2]-p[:,0])/(2*material['shear'])])

def valid_response(xyz,K,C,fixed,X,Z):
    """Revalidate every cached RHS against CURRENT matrices, not a filename."""
    if X.shape!=(xyz.size,C.shape[0]) or not np.isfinite(X).all():return False
    rhs=C.T.toarray();res=K@X-rhs
    if len(fixed):
        if Z.shape!=(xyz.size,0) or np.max(abs(X[fixed]))>1e-12:return False
        res[fixed]=0
    else:
        expected=rigid(xyz,xyz.mean(axis=0))
        if Z.shape!=expected.shape or not np.allclose(Z,expected,rtol=0,atol=1e-12):return False
        Q=np.linalg.qr(Z,mode='reduced')[0].T
        if np.linalg.norm(Q@X)>1e-7*max(1e-12,np.linalg.norm(X)):return False
        res-=Q.T@(Q@res)
    return np.linalg.norm(res)<=1e-7*max(1e-12,np.linalg.norm(rhs))
