"""Objective C3D4 finite-geometry elastic kernel; DEVELOPMENT ONLY.

Units are mm, N, MPa. The explicitly defined constitutive extension is
W = lambda/2 tr(E_G)^2 + mu E_G:E_G, E_G=(F.T F-I)/2.
This St Venant-Kirchhoff model has the unchanged isotropic infinitesimal
moduli. It is a new finite-geometry development model, not permission to
reuse or relabel the old linear assembly solutions. Contact/assembly laws,
validity limits and strength acceptance are outside this kernel.
"""
from dataclasses import dataclass
import numpy as np
from scipy import sparse


@dataclass(frozen=True)
class Reference:
    xyz: np.ndarray
    tets: np.ndarray
    gradient: np.ndarray
    volume: np.ndarray
    edof: np.ndarray


def reference(xyz,tets):
    xyz=np.array(xyz,dtype=float,copy=True);tets=np.array(tets,copy=True)
    if xyz.ndim!=2 or xyz.shape[1]!=3 or not len(xyz) or not np.isfinite(xyz).all():
        raise ValueError('Finite reference coordinates required')
    if tets.ndim!=2 or tets.shape[1]!=4 or not len(tets) or tets.dtype.kind not in 'iu':
        raise ValueError('Integer C3D4 connectivity required')
    if tets.min()<0 or tets.max()>=len(xyz):raise ValueError('Connectivity outside mesh')
    p=xyz[tets];matrix=np.swapaxes(p[:,1:]-p[:,:1],1,2)
    determinant=np.linalg.det(matrix);volume=np.abs(determinant)/6
    # Same absolute reference-volume limit as the existing linear C3D4 kernel.
    if volume.min()<=1e-13:raise ValueError('Degenerate reference tetrahedron')
    gradient=np.empty((len(tets),4,3));gradient[:,1:]=np.linalg.inv(matrix)
    gradient[:,0]=-gradient[:,1:].sum(axis=1)
    edof=(3*tets[:,:,None]+np.arange(3)).reshape(-1,12)
    for a in (xyz,tets,gradient,volume,edof):a.flags.writeable=False
    return Reference(xyz,tets,gradient,volume,edof)


def material(E,nu):
    E=float(E);nu=float(nu)
    if not np.isfinite([E,nu]).all() or E<=0 or not -1<nu<.5:raise ValueError('Invalid isotropic moduli')
    return E*nu/((1+nu)*(1-2*nu)),E/(2*(1+nu))


def elements(gradient,volume,current,E,nu,tangent=True):
    gradient=np.asarray(gradient);volume=np.asarray(volume);current=np.asarray(current)
    if gradient.shape!=current.shape or current.shape!=(len(volume),4,3) or not np.isfinite(current).all():
        raise ValueError('Finite current C3D4 coordinates required')
    lam,mu=material(E,nu);eye=np.eye(3)
    F=np.einsum('eia,eiJ->eaJ',current,gradient)
    jacobian=np.linalg.det(F)
    if not np.isfinite(jacobian).all() or np.any(jacobian<=0):raise ValueError('Inverted or collapsed current element')
    green=(np.einsum('eaJ,eaK->eJK',F,F)-eye)/2
    trace=np.trace(green,axis1=1,axis2=2)
    second=lam*trace[:,None,None]*eye+2*mu*green
    first=F@second
    energy=volume*(lam/2*trace**2+mu*np.einsum('eJK,eJK->e',green,green))
    residual=volume[:,None,None]*np.einsum('eaJ,eiJ->eia',first,gradient)
    cauchy=(first@np.swapaxes(F,1,2))/jacobian[:,None,None]
    stiffness=None
    if tangent:
        fg=np.einsum('eaJ,eiJ->eia',F,gradient)
        gs=np.einsum('eiJ,eJL,ejL->eij',gradient,second,gradient)
        gg=np.einsum('eiJ,ejJ->eij',gradient,gradient)
        ff=F@np.swapaxes(F,1,2)
        k=(np.einsum('eij,ab->eiajb',gs,eye)
           +lam*np.einsum('eia,ejb->eiajb',fg,fg)
           +mu*np.einsum('eja,eib->eiajb',fg,fg)
           +mu*np.einsum('eij,eab->eiajb',gg,ff))
        stiffness=(volume[:,None,None,None,None]*k).reshape(-1,12,12)
    if not all(np.isfinite(a).all() for a in (energy,residual,cauchy)) or (stiffness is not None and not np.isfinite(stiffness).all()):
        raise ArithmeticError('Nonfinite finite-geometry response')
    return dict(energy=energy,residual=residual.reshape(-1,12),tangent=stiffness,
                F=F,jacobian=jacobian,green_strain=green,cauchy=cauchy)


def assemble(ref,displacement,E,nu,tangent=True,fields=False,chunk_size=4096):
    u=np.asarray(displacement,dtype=float)
    if u.shape!=ref.xyz.shape or not np.isfinite(u).all():raise ValueError('Displacement shape or values invalid')
    if not isinstance(chunk_size,int) or chunk_size<=0:raise ValueError('Positive chunk size required')
    n=ref.xyz.size;residual=np.zeros(n);energy=0.
    K=sparse.csr_matrix((n,n)) if tangent else None
    saved=[];minimum_jacobian=float('inf')
    for start in range(0,len(ref.tets),chunk_size):
        sl=slice(start,start+chunk_size);idx=ref.tets[sl];edof=ref.edof[sl]
        value=elements(ref.gradient[sl],ref.volume[sl],(ref.xyz+u)[idx],E,nu,tangent)
        energy+=float(value['energy'].sum());np.add.at(residual,edof.ravel(),value['residual'].ravel())
        minimum_jacobian=min(minimum_jacobian,float(value['jacobian'].min()))
        if tangent:
            rr=np.repeat(edof,12,axis=1).ravel();cc=np.tile(edof,(1,12)).ravel()
            K+=sparse.coo_matrix((value['tangent'].ravel(),(rr,cc)),shape=(n,n)).tocsr()
        if fields:saved.append({k:value[k] for k in ('F','jacobian','green_strain','cauchy')})
    return dict(energy_Nmm=energy,internal_force_N=residual,tangent_N_per_mm=K,
        minimum_jacobian=minimum_jacobian,
        fields={k:np.concatenate([r[k] for r in saved]) for k in saved[0]} if saved else None)
