"""Finite connected coplanar patch migration for a rigid initialization branch.

Every master triangle comes from the complete volume-derived boundary. Only
edge-connected, same-oriented coplanar facets join the patch. Acceptance uses
the union of those ORIGINAL triangles, not their convex hull. Algebraic trials
are explicitly separate from finite patch/source-cone admissibility. This is
not a material contact law or proof of global separation, pressure or strength.
"""
import numpy as np
from scipy.optimize import nnls
from .rigid_contact import RigidVertexFace
from .finite_contact import plane_gap_trial


def coplanar_patch(surface,seed,*,plane_tolerance_mm=1e-10,normal_tolerance=1e-12):
    if not 0<=seed<len(surface.faces) or min(plane_tolerance_mm,normal_tolerance)<=0:raise ValueError('Original seed and explicit positive tolerances required')
    f=surface.faces;v=surface.positions[f];normals=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0]);normals/=np.linalg.norm(normals,axis=1)[:,None]
    n=normals[seed];origin=v[seed,0]
    eligible=(np.linalg.norm(normals-n,axis=1)<=normal_tolerance)&(np.max(abs((v-origin)@n),axis=1)<=plane_tolerance_mm)
    edges={}
    for i,face in enumerate(f):
        if not eligible[i]:continue
        for a,b in ((face[0],face[1]),(face[1],face[2]),(face[2],face[0])):edges.setdefault(tuple(sorted((int(a),int(b)))),[]).append(i)
    seen={seed};pending=[seed]
    while pending:
        i=pending.pop();face=f[i]
        for a,b in ((face[0],face[1]),(face[1],face[2]),(face[2],face[0])):
            for j in edges[tuple(sorted((int(a),int(b))))]:
                if j not in seen:seen.add(j);pending.append(j)
    return dict(faces=np.array(sorted(seen),int),normal=n.copy(),origin=origin.copy(),plane_tolerance_mm=plane_tolerance_mm,normal_tolerance=normal_tolerance,
                max_plane_defect_mm=float(np.max(abs((v[sorted(seen)]-origin)@n))),max_normal_defect=float(np.max(np.linalg.norm(normals[sorted(seen)]-n,axis=1))))


class RigidVertexPatch(RigidVertexFace):
    def __init__(self,source,source_vertex,source_columns,source_center,target,target_face,target_columns,target_center):
        super().__init__(source,source_vertex,source_columns,source_center,target,target_face,target_columns,target_center)
        self.patch=coplanar_patch(target,target_face);self.triangles=target.positions[target.faces[self.patch['faces']]].copy()
        self.target_center=np.array(target_center,float);self.source_reference=source.positions[source_vertex].copy()

    def evaluate(self,q,*,trial=False):
        states=[p.state(q) for p in self.ports];positions=np.array([s['point'] for s in states]);local=plane_gap_trial(positions[0],positions[1:])
        B=np.zeros((12,len(self.columns)))
        for i,(s,ix) in enumerate(zip(states,self.local)):B[3*i:3*i+3,ix]=s['jacobian'][:3]
        def hp(direction,multipliers):
            d=np.asarray(direction,float);lam=np.asarray(multipliers,float)
            if d.shape!=self.columns.shape or lam.shape!=(1,) or not np.isfinite(np.r_[d,lam]).all():raise ValueError('Exact finite contact direction/multiplier required')
            ans=B.T@(local['hessian']@(B@d))
            for i,(p,s,ix) in enumerate(zip(self.ports,states,self.local)):ans[ix]+=p.jacobian_direction(s,d[ix])[:3].T@local['gradient'][3*i:3*i+3]
            return lam[0]*ans
        result=dict(columns=self.columns.copy(),values_mm=np.array([local['gap_mm']]),jacobian=(local['gradient']@B)[None],hessian_product=hp,
                    normal=local['normal'],algebraic_trial_only=bool(trial),finite_patch_verified=False,source_cone_verified=False,no_initial_gap_subtraction=True,
                    material_contact_law=False,complete_contact_manifold=False)
        if trial:return result
        normals=self.normals@states[0]['rotation'].T;coeff,res=nnls(normals.T,-local['normal'],maxiter=1000)
        if res>1e-8:raise ValueError('Current contact normal is outside source outward cone')
        # Invert the master rigid transformation and test the exact original
        # finite union. This also accepts internal triangulation seams without
        # extending the physical patch beyond its boundary or filling a hole.
        R=states[1]['rotation'];seed_reference=self.ports[1].center
        projected=local['projected_point'];p=R.T@(projected-states[1]['point'])+seed_reference
        e1=self.triangles[:,1]-self.triangles[:,0];e2=self.triangles[:,2]-self.triangles[:,0];d=p-self.triangles[:,0]
        aa=np.einsum('ij,ij->i',e1,e1);bb=np.einsum('ij,ij->i',e1,e2);cc=np.einsum('ij,ij->i',e2,e2);u=np.einsum('ij,ij->i',d,e1);w=np.einsum('ij,ij->i',d,e2);det=aa*cc-bb*bb
        beta1=(cc*u-bb*w)/det;beta2=(aa*w-bb*u)/det;beta=np.column_stack((1-beta1-beta2,beta1,beta2));ids=np.flatnonzero(beta.min(axis=1)>=-1e-10)
        if not len(ids):raise ValueError('Projection leaves the original finite connected patch')
        result.update(algebraic_trial_only=False,finite_patch_verified=True,source_cone_verified=True,source_normal_residual=float(res),source_normal_coefficients=coeff,
                      containing_original_faces=self.patch['faces'][ids],containing_barycentric=beta[ids],patch_faces=self.patch['faces'].copy(),patch_defect_mm=self.patch['max_plane_defect_mm'])
        return result
