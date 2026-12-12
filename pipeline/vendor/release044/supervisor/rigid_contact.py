"""Exact rigid vertex/finite-face active branch, development initialization only.

Original solid vertex and outward convex star are bound. The master point must
remain strictly inside its original finite triangle. Current normals, rotations,
force work and full Hessian update; a branch change rejects. This is NOT a
replacement for material contact, complete manifold or equilibrium validation.
"""
import numpy as np
from scipy.optimize import nnls
from .finite_rigid import RigidPort
from .finite_contact import face_gap


class RigidVertexFace:
    def __init__(self,source,source_vertex,source_columns,source_center,target,target_face,target_columns,target_center):
        if source_vertex not in source.node_faces:raise ValueError('Original boundary vertex required')
        if np.intersect1d(source_columns,target_columns).size:raise ValueError('Distinct contact bodies required')
        self.source_vertex=int(source_vertex);self.target_face=int(target_face)
        ids=sorted(source.node_faces[source_vertex]);v=source.positions[source.faces[ids]];p=source.positions[source_vertex]
        normals=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0]);normals/=np.linalg.norm(normals,axis=1)[:,None]
        star=source.positions[np.unique(source.faces[ids])]
        error=float(np.max(np.einsum('ij,ikj->ik',normals,star[None]-v[:,:1])))
        if error>1e-9:raise ValueError('Source vertex is not a convex polyhedral star')
        self.normals=normals.copy();self.local_convex_error=error
        self.ports=[RigidPort.bind(np.asarray(source_columns),source_center,p)]
        self.ports += [RigidPort.bind(np.asarray(target_columns),target_center,p) for p in target.positions[target.faces[target_face]]]
        self.columns=np.union1d(source_columns,target_columns);self.local=[np.searchsorted(self.columns,p.columns) for p in self.ports]

    def evaluate(self,q):
        states=[p.state(q) for p in self.ports];positions=np.array([s['point'] for s in states]);local=face_gap(positions[0],positions[1:])
        normals=self.normals@states[0]['rotation'].T;coeff,res=nnls(normals.T,-local['normal'],maxiter=1000)
        if res>1e-8:raise ValueError('Current contact normal is outside source outward cone')
        B=np.zeros((12,len(self.columns)))
        for i,(s,ix) in enumerate(zip(states,self.local)):B[3*i:3*i+3,ix]=s['jacobian'][:3]
        gradient=local['gradient']@B
        def hessian_product(direction,multipliers):
            d=np.asarray(direction,float);lam=np.asarray(multipliers,float)
            if d.shape!=self.columns.shape or lam.shape!=(1,) or not np.isfinite(np.r_[d,lam]).all():raise ValueError('Exact contact direction/multiplier required')
            answer=B.T@(local['hessian']@(B@d))
            for i,(p,s,ix) in enumerate(zip(self.ports,states,self.local)):
                dB=p.jacobian_direction(s,d[ix])[:3];answer[ix]+=dB.T@local['gradient'][3*i:3*i+3]
            return lam[0]*answer
        return dict(columns=self.columns.copy(),values_mm=np.array([local['gap_mm']]),jacobian=gradient[None],hessian_product=hessian_product,
            normal=local['normal'],projected_barycentric=local['barycentric'],source_normal_residual=float(res),source_normal_coefficients=coeff,
            no_initial_gap_subtraction=True,finite_triangle_branch_verified=True,material_contact_law=False,complete_contact_manifold=False)
