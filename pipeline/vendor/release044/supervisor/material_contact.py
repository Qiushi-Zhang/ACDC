"""Exact full-material vertex/face branch with current volume-bound normals.

This is an explicitly selected smooth unilateral contact ROW, not an automatic
contact law or complete surface discretization. All participating material
coordinates remain free. Gap gradients act on the actual source vertex and
three actual master FE nodes. Adjacent material volume and the entire source
vertex star independently gate final admissibility. A deformed nominal planar
patch is never silently kept planar or made rigid.
"""
from dataclasses import dataclass
import numpy as np
from .contact_features import FeatureSurface
from .finite_contact import plane_gap_trial


@dataclass(frozen=True)
class MaterialBoundary:
    surface: FeatureSurface
    tets: np.ndarray
    offset: int

    @classmethod
    def bind(cls,xyz,tets,triangles=None,*,offset=0):
        if not isinstance(offset,(int,np.integer)) or offset<0:
            raise ValueError('Nonnegative material coordinate offset required')
        surface=FeatureSurface.bind(xyz,tets,triangles)
        t=np.array(tets,copy=True);t.flags.writeable=False
        surface.positions.flags.writeable=False;surface.faces.flags.writeable=False
        return cls(surface,t,int(offset))

    def positions(self,u,nodes):
        c=(3*np.asarray(nodes)[:,None]+np.arange(3)).ravel()+self.offset
        if np.max(c,initial=-1)>=len(u):raise ValueError('Incomplete global material state')
        return self.surface.positions[nodes]+u[c].reshape(-1,3)


class MaterialVertexFace:
    """One selected finite master triangle, without a fixed-normal assumption.

    Interior facet association is strict. A seam, outside projection, inverted
    adjacent element or source normal outside the CURRENT convex star rejects.
    Off-branch trial derivatives are available but explicitly uncertified.
    Release/active-set selection and whole-solid checks belong to the caller.
    """
    def __init__(self,source,vertex,target,face,*,identity):
        if not isinstance(source,MaterialBoundary) or not isinstance(target,MaterialBoundary):
            raise ValueError('Two independently volume-bound material boundaries required')
        if not isinstance(identity,str) or not identity:raise ValueError('Explicit contact identity required')
        if (not isinstance(vertex,(int,np.integer)) or vertex not in source.surface.node_faces or
            not isinstance(face,(int,np.integer)) or face<0 or face>=len(target.surface.faces)):
            raise ValueError('Original boundary vertex and face required')
        sa=source.offset;sb=sa+source.surface.positions.size
        ta=target.offset;tb=ta+target.surface.positions.size
        if max(sa,ta)<min(sb,tb):raise ValueError('Distinct material bodies must not overlap coordinate ranges')
        self.source=source;self.target=target;self.vertex=int(vertex);self.face=int(face);self.id=identity
        self.master=target.surface.faces[face].copy()
        self.incident=sorted(source.surface.node_faces[vertex])
        sf=source.surface.faces[self.incident]
        self.source_volume=np.flatnonzero(np.any(source.tets==vertex,axis=1))
        self.target_volume=np.flatnonzero(np.isin(target.tets,self.master).sum(axis=1)==3)
        if not len(self.source_volume) or len(self.target_volume)!=1:
            raise ValueError('Complete adjacent original material volume required')
        self.source_nodes=np.unique(source.tets[self.source_volume]);self.target_nodes=target.tets[self.target_volume].ravel()
        self.local_faces=np.searchsorted(self.source_nodes,sf)
        self.local_vertex=int(np.searchsorted(self.source_nodes,vertex))
        self.local_adjacency={}
        for i,row in enumerate(self.local_faces):
            for n in row:self.local_adjacency.setdefault(int(n),set()).add(i)
        self.local_tets=np.searchsorted(self.source_nodes,source.tets[self.source_volume])
        self.source_determinants=self.determinants(source.surface.positions[self.source_nodes],self.local_tets)
        self.target_determinants=self.determinants(target.surface.positions[self.target_nodes],np.arange(4).reshape(1,4))
        self.columns=np.r_[source.offset+3*vertex+np.arange(3),
                           (target.offset+3*self.master[:,None]+np.arange(3)).ravel()]
        if len(set(self.columns))!=12:raise ValueError('Material contact nodes alias')
        self.columns.flags.writeable=False

    @staticmethod
    def determinants(x,t):
        v=x[t];return np.linalg.det(np.transpose(v[:,1:]-v[:,:1],(0,2,1)))

    def evaluate(self,u,*,trial=False):
        u=np.asarray(u,float)
        if u.ndim!=1 or not np.isfinite(u[self.columns]).all():raise ValueError('Finite global material state required')
        p=self.source.positions(u,np.array([self.vertex]))[0]
        triangle=self.target.positions(u,self.master)
        r=plane_gap_trial(p,triangle)
        result=dict(id=self.id,gap_mm=r['gap_mm'],columns=self.columns,
            gradient=r['gradient'],hessian=r['hessian'],normal=r['normal'],
            projected_barycentric=r['barycentric'],source_vertex=self.vertex,target_face=self.face,
            algebraic_trial_only=bool(trial),finite_face_verified=False,source_cone_verified=False,
            adjacent_volume_verified=False,all_participating_material_dofs_retained=True,
            no_initial_gap_subtraction=True,complete_contact_manifold_certified=False,
            material_equilibrium=False,strength_verdict=None)
        if trial:return result
        if np.min(r['barycentric'])<=1e-10:
            raise ValueError('Final material projection is not a strict finite face interior')
        sx=self.source.positions(u,self.source_nodes);tx=self.target.positions(u,self.target_nodes)
        if not np.isfinite(np.r_[sx.ravel(),tx.ravel()]).all():raise ValueError('Nonfinite adjacent material volume')
        ratios=np.r_[self.determinants(sx,self.local_tets)/self.source_determinants,
                     self.determinants(tx,np.arange(4).reshape(1,4))/self.target_determinants]
        if not np.isfinite(ratios).all() or ratios.min()<=1e-12:
            raise ValueError('Inverted or collapsed adjacent material volume')
        local=FeatureSurface(sx,self.local_faces,self.local_adjacency)
        bary=(self.local_faces[0]==self.local_vertex).astype(float)
        certificate=local.normal_certificate(0,bary,-r['normal'],normal_tolerance=1e-8)
        if not certificate['valid']:raise ValueError('Current source material normal cone not admissible')
        # Current master orientation is checked against its unique volume owner
        # again; no original undeformed normal is reused as a contact direction.
        inward=float(r['normal']@(tx.mean(axis=0)-triangle.mean(axis=0)))
        if inward>=0:raise ValueError('Current master orientation is not outward')
        return dict(result,finite_face_verified=True,source_cone_verified=True,
            adjacent_volume_verified=True,minimum_adjacent_jacobian=float(ratios.min()),
            source_normal_certificate=certificate,master_owner_inward_mm=inward)
