"""Exact full-material StVK tangent products without element/global K storage.

The constitutive model and force/field evaluation are the existing explicit
development finite_bulk model. Directional products differentiate first Piola
stress exactly. No condensation, pins, springs or reduced displacement ansatz.
Frozen element states belong to one Newton iterate and have bounded deadlines.
"""
import time
import numpy as np
from scipy.sparse.linalg import LinearOperator
from .finite_bulk import elements,material,reference


def assemble(ref,displacement,E,nu,tangent=True,fields=False,*,deadline,chunk_size=4096):
    u=np.asarray(displacement,float)
    if u.shape!=ref.xyz.shape or not np.isfinite(u).all():raise ValueError('Complete finite material displacement required')
    if not isinstance(chunk_size,int) or chunk_size<1:raise ValueError('Bounded positive element chunk required')
    def check():
        if time.monotonic()>=deadline:raise TimeoutError('Full-material operator deadline')
    check();lam,mu=material(E,nu);n=ref.xyz.size;force=np.zeros(n);diagonal=np.zeros(n);energy=0.;minimum=np.inf;saved=[];states=[]
    current=ref.xyz+u
    for start in range(0,len(ref.tets),chunk_size):
        check();sl=slice(start,start+chunk_size);g=ref.gradient[sl];v=ref.volume[sl];dof=ref.edof[sl]
        r=elements(g,v,current[ref.tets[sl]],E,nu,False)
        energy+=float(r['energy'].sum());np.add.at(force,dof.ravel(),r['residual'].ravel());minimum=min(minimum,float(r['jacobian'].min()))
        if fields:saved.append({k:r[k] for k in ('F','jacobian','green_strain','cauchy')})
        if tangent:
            F=r['F'].copy();S=lam*np.trace(r['green_strain'],axis1=1,axis2=2)[:,None,None]*np.eye(3)+2*mu*r['green_strain']
            F.flags.writeable=False;S.flags.writeable=False;states.append((sl,F,S))
            fg=np.einsum('eaJ,eiJ->eia',F,g);gs=np.einsum('eiJ,eJK,eiK->ei',g,S,g);gg=np.einsum('eiJ,eiJ->ei',g,g);ff=np.einsum('eaJ,eaJ->ea',F,F)
            diag=v[:,None,None]*(gs[:,:,None]+(lam+mu)*fg**2+mu*gg[:,:,None]*ff[:,None,:])
            np.add.at(diagonal,dof.ravel(),diag.ravel())
    def product(direction):
        check();d=np.asarray(direction,float)
        if d.shape!=(n,) or not np.isfinite(d).all():raise ValueError('Finite complete tangent direction required')
        result=np.zeros(n)
        for sl,F,S in states:
            check();g=ref.gradient[sl];v=ref.volume[sl];edof=ref.edof[sl]
            dF=np.einsum('eia,eiJ->eaJ',d[edof].reshape(-1,4,3),g)
            FtD=np.swapaxes(F,1,2)@dF;dGreen=(FtD+np.swapaxes(FtD,1,2))/2
            dS=lam*np.trace(dGreen,axis1=1,axis2=2)[:,None,None]*np.eye(3)+2*mu*dGreen
            dP=dF@S+F@dS
            local=v[:,None,None]*np.einsum('eaJ,eiJ->eia',dP,g)
            np.add.at(result,edof.ravel(),local.ravel())
        if not np.isfinite(result).all():raise ArithmeticError('Nonfinite exact material tangent product')
        check();return result
    if not np.isfinite(np.r_[force,diagonal,energy,minimum]).all():raise ArithmeticError('Nonfinite material operator state')
    check();return dict(energy_Nmm=energy,internal_force_N=force,minimum_jacobian=minimum,
        tangent_N_per_mm=LinearOperator((n,n),matvec=product,rmatvec=product,dtype=float) if tangent else None,
        tangent_diagonal_N_per_mm=diagonal if tangent else None,
        fields={k:np.concatenate([r[k] for r in saved]) for k in saved[0]} if saved else None,
        tangent_storage='exact frozen element F/S directional products',
        stored_tangent_state_bytes=sum(F.nbytes+S.nbytes for _,F,S in states),
        all_material_nodes_retained=True,element_or_global_stiffness_assembled=False)


class Bodies:
    """Original mixed-body layout, zero elastic operator on rigid drivers."""
    def __init__(self,specs,*,deadline):
        self.parts=[];self.size=0;self.deadline=deadline;specs=list(specs)
        if len({b['id'] for b in specs})!=len(specs) or not specs:raise ValueError('Unique original bodies required')
        for b in specs:
            if b['behavior']=='deformable':
                ref=reference(b['xyz'],b['tets']);material(b['E'],b['nu']);size=ref.xyz.size
                self.parts.append(dict(id=b['id'],start=self.size,end=self.size+size,ref=ref,E=b['E'],nu=b['nu']))
            elif b['behavior']=='rigid':
                size=6;self.parts.append(dict(id=b['id'],start=self.size,end=self.size+size,ref=None))
            else:raise ValueError('Explicit supported body behavior required')
            self.size+=size
    def __call__(self,u,tangent=True,fields=False):
        u=np.asarray(u,float)
        if u.shape!=(self.size,) or not np.isfinite(u).all():raise ValueError('Complete original mixed state required')
        f=np.zeros(self.size);diag=np.zeros(self.size);blocks=[];saved={};energy=0.;jac=np.inf;storage=0
        for p in self.parts:
            if time.monotonic()>=self.deadline:raise TimeoutError('Mixed material operator deadline')
            if p['ref'] is None:continue
            sl=slice(p['start'],p['end']);r=assemble(p['ref'],u[sl].reshape(-1,3),p['E'],p['nu'],tangent,fields,deadline=self.deadline)
            energy+=r['energy_Nmm'];f[sl]=r['internal_force_N'];jac=min(jac,r['minimum_jacobian']);storage+=r['stored_tangent_state_bytes']
            if tangent:diag[sl]=r['tangent_diagonal_N_per_mm'];blocks.append((sl,r['tangent_N_per_mm']))
            if fields:saved[p['id']]=r['fields']
        def product(d):
            if time.monotonic()>=self.deadline:raise TimeoutError('Mixed material operator deadline')
            d=np.asarray(d,float)
            if d.shape!=(self.size,) or not np.isfinite(d).all():raise ValueError('Finite full mixed tangent direction required')
            y=np.zeros(self.size)
            for sl,op in blocks:y[sl]=op@d[sl]
            return y
        return dict(energy_Nmm=energy,internal_force_N=f,minimum_jacobian=jac if np.isfinite(jac) else 1.,
            tangent_N_per_mm=LinearOperator((self.size,self.size),matvec=product,rmatvec=product,dtype=float) if tangent else None,
            tangent_diagonal_N_per_mm=diag if tangent else None,fields=saved if fields else None,
            stored_tangent_state_bytes=storage,element_or_global_stiffness_assembled=False,
            all_material_nodes_retained=True,rigid_driver_stiffness_added=False)
