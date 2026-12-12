"""Measured material patch -> objective finite joint -> nodal derivatives.

Exact Hessian-vector products avoid quadratic storage in patch-node count.
These equations are a separate finite-geometry development extension. Ideal
joint equations alone do not prove finite CAD contact remains engaged; no gear
contact, extra restraint, stiffness or strength verdict is supplied here.
"""
from dataclasses import dataclass
import numpy as np
from . import finite_patch_pose as pose
from . import finite_joint as joint


@dataclass(frozen=True)
class Patch:
    columns: np.ndarray
    nodes: np.ndarray
    samples: np.ndarray
    ids: np.ndarray
    barycentric: np.ndarray
    weights: np.ndarray
    center: np.ndarray

    @classmethod
    def bind(cls,reference_nodes,ids,barycentric,weights,center):
        x=np.asarray(reference_nodes,float);ids=np.asarray(ids)
        samples=pose.interpolate_patch(x,ids,barycentric)
        weights=np.array(weights,float,copy=True);center=np.array(center,float,copy=True)
        pose.fit(samples,samples,weights,center)
        unique,indices=np.unique(ids,return_inverse=True);local=indices.reshape(ids.shape)
        columns=(3*unique[:,None]+np.arange(3)).ravel()
        arrays=[columns,x[unique].copy(),samples,local,np.array(barycentric,float,copy=True),weights,center]
        for a in arrays:a.flags.writeable=False
        return cls(*arrays)

    def state(self,u):
        u=np.asarray(u,float)
        if u.ndim!=1 or self.columns.max()>=len(u) or not np.isfinite(u[self.columns]).all():raise ValueError('Invalid patch displacement')
        current_nodes=self.nodes+u[self.columns].reshape(-1,3)
        current=pose.interpolate_patch(current_nodes,self.ids,self.barycentric)
        p=pose.fit(self.samples,current,self.weights,self.center)
        columns,J=pose.nodal_jacobian(self.samples,current,self.weights,self.center,self.ids,self.barycentric)
        if not np.array_equal(columns,np.arange(len(self.columns))):raise ArithmeticError('Patch local mapping is incomplete')
        return dict(point=self.center+p['translation_at_center'],rotation=p['rotation_matrix'],
                    samples=current,jacobian=J,fit_residual_mm=p['weighted_rms_residual'])

    def jacobian_direction(self,state,direction):
        direction=np.asarray(direction,float)
        if direction.shape!=self.columns.shape:raise ValueError('Wrong patch direction size')
        _,dJ=pose.nodal_jacobian_direction(self.samples,state['samples'],self.weights,self.center,
            self.ids,self.barycentric,direction.reshape(-1,3))
        return dJ


class Joint:
    def __init__(self,kind,frame,patch_a,patch_b,rotation_length=10.):
        if kind not in joint.ROWS:raise NotImplementedError('Unsupported finite joint: '+str(kind))
        if np.intersect1d(patch_a.columns,patch_b.columns).size:raise ValueError('Joint must connect distinct material bodies')
        self.kind=kind;self.frame=joint.rotation_matrix(frame).copy();self.a=patch_a;self.b=patch_b
        if not np.isfinite(rotation_length) or rotation_length<=0:raise ValueError('Invalid rotation scale')
        self.length=rotation_length;self.columns=np.union1d(patch_a.columns,patch_b.columns)
        self.ia=np.searchsorted(self.columns,patch_a.columns);self.ib=np.searchsorted(self.columns,patch_b.columns)

    def evaluate(self,u):
        a=self.a.state(u);b=self.b.state(u)
        args=(self.kind,self.frame,a['point'],a['rotation'],b['point'],b['rotation'])
        r=joint.evaluate(*args,rotation_length=self.length);J=r['jacobian']
        derivative=np.zeros((len(r['value']),len(self.columns)))
        derivative[:,self.ia]=J[:,:6]@a['jacobian'];derivative[:,self.ib]=J[:,6:]@b['jacobian']
        def hessian_product(direction,multipliers):
            direction=np.asarray(direction,float);multipliers=np.asarray(multipliers,float)
            if direction.shape!=self.columns.shape or multipliers.shape!=r['value'].shape or not np.isfinite(np.r_[direction,multipliers]).all():
                raise ValueError('Invalid joint Hessian-vector inputs')
            da=direction[self.ia];db=direction[self.ib]
            spatial=np.r_[a['jacobian']@da,b['jacobian']@db]
            dJ=joint.jacobian_direction(*args,spatial,rotation_length=self.length)
            ha=(multipliers@dJ[:,:6])@a['jacobian']+(multipliers@J[:,:6])@self.a.jacobian_direction(a,da)
            hb=(multipliers@dJ[:,6:])@b['jacobian']+(multipliers@J[:,6:])@self.b.jacobian_direction(b,db)
            answer=np.zeros(len(self.columns));answer[self.ia]=ha;answer[self.ib]=hb
            return answer
        return dict(columns=self.columns.copy(),values_mm=r['value'],jacobian=derivative,
            hessian_product=hessian_product,fit_residuals_mm=[a['fit_residual_mm'],b['fit_residual_mm']],
            finite_CAD_engagement_certified=False,physical_constraints_added=0,
            scope='Ideal finite joint material kinematics only')
