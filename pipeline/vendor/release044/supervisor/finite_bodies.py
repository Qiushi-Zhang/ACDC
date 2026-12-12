"""Sparse assembly of independently material-bound finite elastic bodies.

All reference nodes and tetrahedra are retained, with no reduced displacement
ansatz and no recovered old linear stress fields. Interfaces are supplied by
the separate validated constraint/contact layer. Rigid motor bodies require a
separate generalized-coordinate adapter and are not silently made elastic.
"""
import numpy as np
from scipy import sparse
from .finite_bulk import reference,material,assemble


class Bodies:
    def __init__(self,bodies):
        self.parts=[];seen=set();offset=0
        for body in bodies:
            name=body['id']
            if not isinstance(name,str) or not name or name in seen:raise ValueError('Unique body identities required')
            if body.get('behavior','deformable')!='deformable':raise NotImplementedError('Separate rigid-body adapter required')
            seen.add(name);ref=reference(body['xyz'],body['tets']);E=float(body['E']);nu=float(body['nu']);material(E,nu)
            self.parts.append(dict(id=name,ref=ref,E=E,nu=nu,start=offset,end=offset+ref.xyz.size))
            offset+=ref.xyz.size
        if not self.parts:raise ValueError('Finite bodies required')
        self.size=offset;self.reference_nodes=np.vstack([p['ref'].xyz for p in self.parts]);self.reference_nodes.flags.writeable=False

    def __call__(self,u,tangent=True,fields=False):
        u=np.asarray(u,float)
        if u.shape!=(self.size,) or not np.isfinite(u).all():raise ValueError('Finite whole-body displacement required')
        force=np.zeros(self.size);energy=0.;jac=np.inf;matrices=[];saved={}
        for part in self.parts:
            sl=slice(part['start'],part['end'])
            value=assemble(part['ref'],u[sl].reshape(-1,3),part['E'],part['nu'],tangent,fields)
            force[sl]=value['internal_force_N'];energy+=value['energy_Nmm'];jac=min(jac,value['minimum_jacobian'])
            if tangent:matrices.append(value['tangent_N_per_mm'])
            if fields:saved[part['id']]=value['fields']
        return dict(energy_Nmm=energy,internal_force_N=force,minimum_jacobian=jac,
                    tangent_N_per_mm=sparse.block_diag(matrices,format='csr') if tangent else None,
                    fields=saved if fields else None,all_material_nodes_retained=True)


class MixedBodies:
    """Full deformable nodal coordinates plus exactly six DOFs per rigid body.

    Rigid drivers contribute identically zero internal force/tangent. Their
    coordinate maps and external virtual work are supplied separately; a
    singular unconnected driver is never cured with a penalty stiffness.
    """
    def __init__(self,bodies):
        bodies=list(bodies);names=[b['id'] for b in bodies]
        if not names or len(set(names))!=len(names) or any(not isinstance(n,str) or not n for n in names):raise ValueError('Unique body identities required')
        if any(b.get('behavior','deformable') not in ('rigid','deformable') for b in bodies):raise ValueError('Explicit supported body behavior required')
        solids=[b for b in bodies if b.get('behavior','deformable')=='deformable']
        self.elastic=Bodies(solids) if solids else None;self.elastic_size=self.elastic.size if self.elastic else 0
        self.parts={};offset=self.elastic_size
        if self.elastic:
            for p in self.elastic.parts:self.parts[p['id']]=dict(p,behavior='deformable')
        for b in bodies:
            if b.get('behavior')!='rigid':continue
            center=np.array(b['center_mm'],float,copy=True)
            if center.shape!=(3,) or not np.isfinite(center).all():raise ValueError('Finite rigid body center required')
            center.flags.writeable=False
            self.parts[b['id']]=dict(id=b['id'],behavior='rigid',center=center,start=offset,end=offset+6);offset+=6
        self.size=offset

    def __call__(self,u,tangent=True,fields=False):
        u=np.asarray(u,float)
        if u.shape!=(self.size,) or not np.isfinite(u).all():raise ValueError('Finite mixed whole-body state required')
        force=np.zeros(self.size);rigid_size=self.size-self.elastic_size
        if self.elastic:
            b=self.elastic(u[:self.elastic_size],tangent,fields);force[:self.elastic_size]=b['internal_force_N']
            K=sparse.block_diag((b['tangent_N_per_mm'],sparse.csr_matrix((rigid_size,rigid_size))),format='csr') if tangent else None
        else:
            b=dict(energy_Nmm=0.,minimum_jacobian=1.,fields={} if fields else None)
            K=sparse.csr_matrix((self.size,self.size)) if tangent else None
        return dict(energy_Nmm=b['energy_Nmm'],internal_force_N=force,tangent_N_per_mm=K,
                    minimum_jacobian=b['minimum_jacobian'],fields=b['fields'],all_material_nodes_retained=True,
                    rigid_driver_stiffness_added=False)
