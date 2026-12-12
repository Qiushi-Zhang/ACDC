"""Finite rigid-fit kinematics for a weighted material surface patch.

This is a development building block, NOT a finite-rotation assembly solver.
It consumes quadrature samples from a measured patch, adds no restraint and
makes no strength decision. The fit minimizes sum(w*|y-(R*x+t)|**2) over SO(3).
Its first variation at rest is the existing weighted linear rigid-fit port.
"""
import numpy as np
from scipy.spatial.transform import Rotation


def _samples(reference,current,weights):
    x=np.asarray(reference,dtype=float);y=np.asarray(current,dtype=float)
    w=np.asarray(weights,dtype=float)
    if x.ndim!=2 or x.shape[1:]!=(3,) or len(x)<3 or y.shape!=x.shape or w.shape!=(len(x),):
        raise ValueError('Patch requires matching 3D quadrature samples and weights')
    if not all(np.isfinite(a).all() for a in (x,y,w)) or np.any(w<=0):
        raise ValueError('Nonfinite samples or nonpositive quadrature weights')
    w=w/w.sum()
    cx=w@x;cy=w@y;r=x-cx;s=y-cy
    # A planar finite patch determines all three rigid rotations; a line does
    # not. Do not pin a missing rotational degree of freedom to obtain a fit.
    eig=np.linalg.eigvalsh((r*w[:,None]).T@r)
    if eig[-1]<=0 or eig[-2]<=1e-12*eig[-1]:
        raise ValueError('Reference patch cannot determine a unique rigid pose')
    return x,y,w,cx,cy,r,s


def fit(reference,current,weights,center):
    x,y,w,cx,cy,r,s=_samples(reference,current,weights)
    center=np.asarray(center,dtype=float)
    if center.shape!=(3,) or not np.isfinite(center).all():raise ValueError('Invalid reference center')
    covariance=(r*w[:,None]).T@s
    U,sv,Vt=np.linalg.svd(covariance)
    orientation=np.linalg.det(Vt.T@U.T)
    correction=np.diag([1.,1.,1. if orientation>=0 else -1.])
    R=Vt.T@correction@U.T
    # The proper-rotation minimizer is nonunique when the sum of two signed
    # singular values vanishes, including collapsed or reflected ambiguous fits.
    signed=sv*np.diag(correction)
    rotational_curvatures=np.array([signed[1]+signed[2],signed[0]+signed[2],signed[0]+signed[1]])
    if rotational_curvatures.min()<=1e-12*max(1e-300,float(sv[0])):
        raise ValueError('Current patch has an ambiguous proper rigid fit')
    translation=cy-center-R@(cx-center)
    prediction=(x-center)@R.T+center+translation
    residual=y-prediction
    # First-order stationarity is checked independently of the SVD formula.
    centered_rotated=r@R.T
    force=(residual*w[:,None]).sum(axis=0)
    moment=(np.cross(centered_rotated,residual)*w[:,None]).sum(axis=0)
    scale=max(1.,np.linalg.norm(r),np.linalg.norm(s))
    if np.linalg.norm(force)>1e-10*scale or np.linalg.norm(moment)>1e-10*scale**2:
        raise ArithmeticError('Rigid-fit stationarity failed')
    return dict(rotation_matrix=R,translation_at_center=translation,
                rotation_vector=Rotation.from_matrix(R).as_rotvec(),
                weighted_rms_residual=float(np.sqrt(np.sum(w*np.sum(residual**2,axis=1)))),
                force_stationarity=force,moment_stationarity=moment,
                curvature_eigenvalues=rotational_curvatures,
                reference_centroid=cx,current_centroid=cy)


def linear_port(reference,weights,center,rotation_length=1.):
    """Independent least-squares derivative, using radian rotations by default."""
    x=np.asarray(reference,float);w=np.asarray(weights,float);c=np.asarray(center,float)
    _samples(x,x,w)
    if c.shape!=(3,) or not np.isfinite(c).all() or not np.isfinite(rotation_length) or rotation_length<=0:
        raise ValueError('Invalid center or rotational coordinate scale')
    r=(x-c)/rotation_length
    Z=np.zeros((len(x),3,6));Z[:,:,:3]=np.eye(3)
    Z[:,0,4]=r[:,2];Z[:,0,5]=-r[:,1]
    Z[:,1,3]=-r[:,2];Z[:,1,5]=r[:,0]
    Z[:,2,3]=r[:,1];Z[:,2,4]=-r[:,0]
    H=np.einsum('qki,qkj,q->ij',Z,Z,w)
    P=(Z.transpose(2,0,1)*w[None,:,None]).reshape(6,-1)
    if np.linalg.cond(H)>1e12:raise ValueError('Linear port ill conditioned')
    return np.linalg.solve(H,P)


def jacobian(reference,current,weights,center):
    """Derivative of translation and spatial incremental rotation vs samples.

    The rotation rows satisfy dR = skew(dtheta) R, not d(rotvec)/dy. This is
    appropriate for virtual work and avoids a coordinate singularity near pi.
    Differentiating stationarity R*H=(R*H).T gives a symmetric 3x3 solve. No
    finite differences or fitted spring constants enter the returned operator.
    """
    x,y,w,cx,cy,r,s=_samples(reference,current,weights)
    pose=fit(x,y,w,center);R=pose['rotation_matrix']
    H=(r*w[:,None]).T@s;K=R@H;K=(K+K.T)/2
    angular=np.trace(K)*np.eye(3)-K
    if np.linalg.cond(angular)>1e12:raise ValueError('Pose derivative ill conditioned')
    result=np.empty((6,3*len(x)));offset=R@(cx-np.asarray(center,float))
    # -vex(R*dH-(R*dH).T) = w*(R*r cross dy). Solve all sample
    # directions together, including large measured patches with 10^4 samples.
    rhs=(np.cross((r@R.T)[:,None,:],np.eye(3)[None,:,:])*w[:,None,None]).transpose(2,0,1).reshape(3,-1)
    result[3:]=np.linalg.solve(angular,rhs)
    offset_cross=np.cross(offset,np.eye(3)).T
    result[:3]=(np.eye(3)[:,None,:]*w[None,:,None]).reshape(3,-1)+offset_cross@result[3:]
    return result


def jacobian_direction(reference,current,weights,center,direction):
    """Exact directional derivative of the spatial pose Jacobian.

    Only 3x3 solves and sample-linear work are needed. No dense (3N)^2 patch
    Hessian, numerical differencing, stiffness or assumed restraint is used.
    Rotation rows are spatial increments, so this operator becomes a symmetric
    Cartesian Hessian only after the objective joint chain rule is completed.
    """
    x,y,w,cx,cy,r,s=_samples(reference,current,weights)
    dy=np.asarray(direction,float)
    if dy.shape!=y.shape or not np.isfinite(dy).all():raise ValueError('Invalid patch direction')
    pose=fit(x,y,w,center);R=pose['rotation_matrix'];J=jacobian(x,y,w,center)
    omega=J[3:]@dy.ravel()
    cross=lambda a:np.cross(a,np.eye(3)).T
    dR=cross(omega)@R
    H=(r*w[:,None]).T@s;dH=(r*w[:,None]).T@(dy-w@dy)
    K=R@H;K=(K+K.T)/2;dK=dR@H+R@dH;dK=(dK+dK.T)/2
    angular=np.trace(K)*np.eye(3)-K;dangular=np.trace(dK)*np.eye(3)-dK
    dr=r@dR.T
    drhs=(np.cross(dr[:,None,:],np.eye(3)[None,:,:])*w[:,None,None]).transpose(2,0,1).reshape(3,-1)
    result=np.empty_like(J);result[3:]=np.linalg.solve(angular,drhs-dangular@J[3:])
    offset=R@(cx-np.asarray(center,float));doffset=dR@(cx-np.asarray(center,float))
    result[:3]=cross(doffset)@J[3:]+cross(offset)@result[3:]
    return result


def _nodal_chain(sample_jacobian,node_ids,barycentric):
    ids=np.asarray(node_ids);bary=np.asarray(barycentric,float)
    Q=np.asarray(sample_jacobian).reshape(6,len(ids),3)
    nodes,indices=np.unique(ids,return_inverse=True);indices=indices.reshape(-1,3)
    J=np.zeros((6,3*len(nodes)))
    for local in range(3):
        for component in range(3):
            np.add.at(J,(np.arange(6)[:,None],3*indices[:,local][None,:]+component),
                      Q[:,:,component]*bary[:,local][None,:])
    return (3*nodes[:,None]+np.arange(3)).ravel(),J


def nodal_jacobian(reference,current,weights,center,node_ids,barycentric):
    """Chain the pose derivative through unchanged parent triangle functions."""
    ids=np.asarray(node_ids);bary=np.asarray(barycentric,float)
    if ids.ndim!=2 or ids.shape[1:]!=(3,) or ids.dtype.kind not in 'iu' or np.any(ids<0):
        raise ValueError('Invalid node references')
    if bary.shape!=ids.shape or len(ids)!=len(reference) or not np.isfinite(bary).all() or np.any(bary < -1e-12) or not np.allclose(bary.sum(axis=1),1,rtol=0,atol=1e-12):
        raise ValueError('Invalid parent interpolation')
    return _nodal_chain(jacobian(reference,current,weights,center),ids,bary)


def nodal_jacobian_direction(reference,current,weights,center,node_ids,barycentric,direction_nodes):
    # Reuse strict interpolation validation; a malformed mapping cannot enter
    # the derivative through an unchecked scatter operation.
    direction=interpolate_patch(direction_nodes,node_ids,barycentric)
    if len(direction)!=len(reference):raise ValueError('Patch direction sample count differs')
    return _nodal_chain(jacobian_direction(reference,current,weights,center,direction),node_ids,barycentric)


def interpolate_patch(node_positions,node_ids,barycentric):
    """Retain original parent-element shape functions at every sample."""
    xyz=np.asarray(node_positions,float);ids=np.asarray(node_ids)
    bary=np.asarray(barycentric,float)
    if xyz.ndim!=2 or xyz.shape[1:]!=(3,) or not np.isfinite(xyz).all():raise ValueError('Invalid nodal coordinates')
    if ids.ndim!=2 or ids.shape[1:]!=(3,) or ids.dtype.kind not in 'iu' or np.any(ids<0) or np.any(ids>=len(xyz)):
        raise ValueError('Invalid surface element node references')
    if bary.shape!=ids.shape or not np.isfinite(bary).all() or np.any(bary < -1e-12) or not np.allclose(bary.sum(axis=1),1,rtol=0,atol=1e-12):
        raise ValueError('Invalid triangle shape functions')
    return np.einsum('qi,qij->qj',bary,xyz[ids])
