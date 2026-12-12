"""Small rigid-body diagnostic of the measured ideal-joint network.

All material bodies are temporarily treated as rigid ONLY to study kinematic
rank and load compatibility. This is never the material stiffness/strength
model, and missing gear laws remain listed. No null mode is called a physical
gauge merely because it is in a nominal Jacobian nullspace.
"""
import copy
import numpy as np
from scipy.linalg import svd
from .finite_rigid import RigidPort,MotorTorque
from .finite_patch_joint import Joint
from .finite_joint import ROWS,rotation_matrix,skew


class RigidDiagnostic:
    def __init__(self,model,anchor_points):
        self.model=copy.deepcopy(model);bodies=model['bodies'];names=[b['id'] for b in bodies]
        if not names or len(names)!=len(set(names)):raise ValueError('Unique measured bodies required')
        self.body={b['id']:b for b in bodies};self.layout={n:(6*i,6*i+6) for i,n in enumerate(names)};self.size=6*len(names)
        expected_anchors={r.rsplit(':Face',1)[0] for r in model['anchors']}
        if set(anchor_points)!=expected_anchors:raise ValueError('Exact original anchored-body coverage required')
        self.fixed=[];self.anchor_evidence=[]
        for n,points in anchor_points.items():
            x=np.asarray(points,float)
            if n not in self.body or x.ndim!=2 or x.shape[1]!=3 or len(x)<3 or not np.isfinite(x).all():raise ValueError('Measured original anchor nodes required')
            c=np.asarray(self.body[n]['center_mm']);B=np.vstack([np.column_stack((np.eye(3),-skew(p-c)/10)) for p in x])
            s=svd(B,compute_uv=False)
            if s[-1]<=1e-10*s[0]:raise ValueError('Original anchor samples do not fix all six rigid motions')
            self.fixed.extend(range(*self.layout[n]));self.anchor_evidence.append(dict(body=n,samples=len(x),rigid_rank=6,smallest_singular_value=float(s[-1])))
        self.free=np.setdiff1d(np.arange(self.size),self.fixed);self.joints=[];self.unsupported=[];self.loads=[]
        for c in model['couplings']:
            if len(c['patches'])!=2 or any(p['body'] not in self.body for p in c['patches']):raise ValueError('Two known measured sides required')
            if c['kind'] not in ROWS:
                self.unsupported.append(dict(id=c['id'],kind=c['kind']));continue
            frame=rotation_matrix(c['frame']);T=np.zeros((6,6));T[:3,:3]=frame.T;T[3:,3:]=frame.T
            if not np.allclose(c['directions'],T[list(ROWS[c['kind']])],rtol=0,atol=1e-12):raise ValueError('Original directions changed')
            ports=[self.port(p['body'],c['point_mm']) for p in c['patches']];self.joints.append((c['id'],Joint(c['kind'],frame,*ports)))
            if c['kind']=='supplied_motor_revolute':
                a,b=[p['body'] for p in c['patches']];f=np.asarray(model['loads'][a]);g=np.asarray(model['loads'][b]);axis=frame[:,2]
                if f.shape!=(6,) or g.shape!=(6,) or not np.isfinite(np.r_[f,g]).all() or np.linalg.norm(f+g)>1e-12 or np.linalg.norm(f[:3])>1e-12 or np.linalg.norm(np.cross(f[3:],axis))>1e-12:
                    raise ValueError('Original internal axial motor load required')
                self.loads.append(MotorTorque(*ports,axis,float(f[3:]@axis*10)))

    def port(self,name,point):return RigidPort.bind(np.arange(*self.layout[name]),self.body[name]['center_mm'],point)

    def groups(self,q):
        return [dict(j.evaluate(q),id=identity) for identity,j in self.joints]

    def matrix(self,q):
        rows=[];values=[]
        for g in self.groups(q):
            J=np.zeros((len(g['values_mm']),self.size));J[:,g['columns']]=g['jacobian'];rows.append(J);values.extend(g['values_mm'])
        return np.vstack(rows) if rows else np.zeros((0,self.size)),np.array(values)

    def load(self,q):
        f=np.zeros(self.size)
        for m in self.loads:
            r=m.evaluate(q);f[r['columns']]+=r['generalized_force_N']
        return f

    def nominal_rank(self,relative_cutoff=1e-10):
        if not 0<relative_cutoff<1e-4:raise ValueError('Explicit numerical rank threshold required')
        J,g=self.matrix(np.zeros(self.size));A=J[:,self.free]
        U,s,V=svd(A,full_matrices=True,lapack_driver='gesvd');threshold=relative_cutoff*max(s,default=0.)
        rank=int(np.sum(s>threshold));null=V[rank:].T;left=U[:,rank:]
        right_error=float(np.max(abs(A@null),initial=0));left_error=float(np.max(abs(left.T@A),initial=0))
        projected=null.T@self.load(np.zeros(self.size))[self.free]
        return dict(jacobian=J,values=g,free_columns=self.free.copy(),right_nullspace=null,left_nullspace=left,
            rank=rank,free_dofs=len(self.free),constraint_rows=len(J),kinematic_nullity=null.shape[1],dual_nullity=left.shape[1],
            singular_values=s,rank_threshold=threshold,right_residual=right_error,left_residual=left_error,
            load_nullspace_projection=projected,load_compatibility_residual_N=float(np.linalg.norm(projected)),
            unsupported=copy.deepcopy(self.unsupported),physical_gauges_certified=False,material_deformation_solved=False,
            finite_constraints_or_contact_path_certified=False,strength_verdict=None)
