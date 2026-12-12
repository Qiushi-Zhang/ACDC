"""Objective finite joint kinematics and exact spatial first derivatives.

These are explicit finite extensions of the published ideal seated joint rows.
They do not certify that finite CAD contact patches remain engaged. In
particular gear-flank contact migration is deliberately unsupported here.
No numerical solver may silently replace it with a fixed normal or weld.
"""
import numpy as np
from scipy.spatial.transform import Rotation

ROWS={
 'seated_no_creep_sliding_cylinder':(0,1,3,4,5),
 'ideal_deep_groove_internal_translation':(0,1,2),
 'nominal_bonded_thread_engagement':(0,1,2,3,4,5),
 'seated_countersink_no_spin_constraint':(0,1,2,3,4),
 'seated_bilateral_backing_plane':(2,3,4),
 'seated_bilateral_axial_stop':(2,),
 'supplied_motor_revolute':(0,1,2,3,4),
 'seated_frictionless_planar_retainer':(2,3,4),
 'seated_frictionless_cylindrical_retainer':(0,1,3,4),
}


def skew(v):
    x,y,z=np.asarray(v,float);return np.array([[0.,-z,y],[z,0.,-x],[-y,x,0.]])


def rotation_matrix(value):
    value=np.asarray(value,float)
    if value.shape!=(3,3) or not np.isfinite(value).all() or not np.allclose(value.T@value,np.eye(3),rtol=0,atol=1e-9) or abs(np.linalg.det(value)-1)>1e-9:
        raise ValueError('Proper orthonormal rotation required')
    return value


def inverse_left_jacobian(phi):
    angle=float(np.linalg.norm(phi));cross=skew(phi)
    if angle>=np.pi-1e-6:raise ValueError('SO3 logarithm branch limit; no invented orientation continuation')
    if angle<1e-4:coefficient=1/12+angle**2/720+angle**4/30240
    else:coefficient=(1-.5*angle/np.tan(.5*angle))/angle**2
    return np.eye(3)-.5*cross+coefficient*(cross@cross)


def inverse_left_jacobian_direction(phi,dphi):
    phi=np.asarray(phi,float);dphi=np.asarray(dphi,float)
    if phi.shape!=(3,) or dphi.shape!=(3,) or not np.isfinite(np.r_[phi,dphi]).all():raise ValueError('Finite rotation direction required')
    inverse_left_jacobian(phi)  # Preserve the same validated logarithm branch.
    angle=float(np.linalg.norm(phi));S=skew(phi);dS=skew(dphi);dot=float(phi@dphi)
    if angle<1e-3:
        coefficient=1/12+angle**2/720+angle**4/30240+angle**6/1209600
        derivative=dot*(1/360+angle**2/7560+angle**4/201600)
    else:
        coefficient=(1-.5*angle/np.tan(.5*angle))/angle**2
        derivative=dot*(-2/angle**4+1/(2*angle**3*np.tan(angle/2))+1/(4*angle**2*np.sin(angle/2)**2))
    return -.5*dS+derivative*(S@S)+coefficient*(dS@S+S@dS)


def evaluate(rule,frame,point_a,rotation_a,point_b,rotation_b,rotation_length=10.):
    if rule not in ROWS:raise NotImplementedError('Finite joint/contact law is not validated: '+str(rule))
    frame=rotation_matrix(frame);a=rotation_matrix(rotation_a);b=rotation_matrix(rotation_b)
    xa=np.asarray(point_a,float);xb=np.asarray(point_b,float)
    if xa.shape!=(3,) or xb.shape!=(3,) or not np.isfinite(np.r_[xa,xb]).all():raise ValueError('Finite current port points required')
    if not np.isfinite(rotation_length) or rotation_length<=0:raise ValueError('Positive rotation coordinate scale required')
    difference=xa-xb;translation=a.T@difference
    phi=Rotation.from_matrix(b.T@a).as_rotvec();J=inverse_left_jacobian(phi)@b.T
    relative=np.r_[translation,rotation_length*phi]
    # Columns are [delta point A, spatial delta theta A, delta point B,
    # spatial delta theta B]. Rotation increments are in physical radians.
    derivative=np.zeros((6,12));derivative[:3,:3]=a.T;derivative[:3,6:9]=-a.T
    derivative[:3,3:6]=a.T@skew(difference)
    derivative[3:,3:6]=rotation_length*J;derivative[3:,9:12]=-rotation_length*J
    transform=np.zeros((6,6));transform[:3,:3]=frame.T;transform[3:,3:]=frame.T
    directions=transform[list(ROWS[rule])]
    return dict(value=directions@relative,jacobian=directions@derivative,
                relative_translation_mm=translation,relative_rotation_rad=phi,
                scope='Ideal joint kinematics; finite CAD contact persistence and equilibrium not certified')


def jacobian_direction(rule,frame,point_a,rotation_a,point_b,rotation_b,direction,rotation_length=10.):
    """Directional derivative in the same spatial tangent coordinates.

    direction=[dpointA, spatial omegaA, dpointB, spatial omegaB]. The caller
    must also differentiate its pose-to-nodal mapping for a Cartesian Hessian.
    """
    base=evaluate(rule,frame,point_a,rotation_a,point_b,rotation_b,rotation_length)
    direction=np.asarray(direction,float)
    if direction.shape!=(12,) or not np.isfinite(direction).all():raise ValueError('Finite joint direction required')
    a=np.asarray(rotation_a);b=np.asarray(rotation_b);d=np.asarray(point_a)-np.asarray(point_b)
    da,wa,db,wb=direction.reshape(4,3);dAt=-a.T@skew(wa);dBt=-b.T@skew(wb)
    phi=base['relative_rotation_rad'];inv=inverse_left_jacobian(phi)
    dphi=inv@b.T@(wa-wb)
    dJ=inverse_left_jacobian_direction(phi,dphi)@b.T+inv@dBt
    derivative=np.zeros((6,12));derivative[:3,:3]=dAt;derivative[:3,6:9]=-dAt
    derivative[:3,3:6]=dAt@skew(d)+a.T@skew(da-db)
    derivative[3:,3:6]=rotation_length*dJ;derivative[3:,9:12]=-rotation_length*dJ
    transform=np.zeros((6,6));transform[:3,:3]=np.asarray(frame).T;transform[3:,3:]=np.asarray(frame).T
    return transform[list(ROWS[rule])]@derivative
