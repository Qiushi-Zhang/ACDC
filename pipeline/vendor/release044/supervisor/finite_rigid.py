"""Finite rigid drivers in explicit scaled exponential coordinates.

The six coordinates are center translation in mm and L times a rotation
vector in radians. They supply zero elastic energy, never a fabricated
material stiffness. This is a development extension, not a strength result.
"""
from dataclasses import dataclass
import numpy as np
from scipy.spatial.transform import Rotation
from .finite_joint import skew


def left_jacobian(phi):
    phi=np.asarray(phi,float)
    if phi.shape!=(3,) or not np.isfinite(phi).all():raise ValueError('Finite rotation vector required')
    a=float(np.linalg.norm(phi));S=skew(phi)
    if a>=np.pi-1e-6:raise ValueError('Rigid coordinate branch limit')
    if a<1e-3:
        b=.5-a*a/24+a**4/720-a**6/40320
        c=1/6-a*a/120+a**4/5040-a**6/362880
    else:b=(1-np.cos(a))/a**2;c=(a-np.sin(a))/a**3
    return np.eye(3)+b*S+c*S@S


def left_jacobian_direction(phi,dphi):
    phi=np.asarray(phi,float);dphi=np.asarray(dphi,float);left_jacobian(phi)
    if dphi.shape!=(3,) or not np.isfinite(dphi).all():raise ValueError('Finite rotation direction required')
    a=float(np.linalg.norm(phi));S=skew(phi);dS=skew(dphi);dot=float(phi@dphi)
    if a<1e-3:
        b=.5-a*a/24+a**4/720-a**6/40320;c=1/6-a*a/120+a**4/5040-a**6/362880
        db=dot*(-1/12+a*a/180-a**4/6720)
        dc=dot*(-1/60+a*a/1260-a**4/60480)
    else:
        b=(1-np.cos(a))/a**2;c=(a-np.sin(a))/a**3
        db=dot*(a*np.sin(a)-2*(1-np.cos(a)))/a**4
        dc=dot*(a*(1-np.cos(a))-3*(a-np.sin(a)))/a**5
    return db*S+b*dS+dc*S@S+c*(dS@S+S@dS)


@dataclass(frozen=True)
class RigidPort:
    columns: np.ndarray
    body_center: np.ndarray
    center: np.ndarray
    length: float

    @classmethod
    def bind(cls,columns,body_center,point,rotation_length=10.):
        c=np.array(columns,copy=True);b=np.array(body_center,float,copy=True);p=np.array(point,float,copy=True)
        if c.shape!=(6,) or c.dtype.kind not in 'iu' or c.min()<0 or len(set(c))!=6:raise ValueError('Six unique rigid coordinates required')
        if b.shape!=(3,) or p.shape!=(3,) or not np.isfinite(np.r_[b,p,rotation_length]).all() or rotation_length<=0:
            raise ValueError('Finite reference rigid pose and positive scale required')
        for value in (c,b,p):value.flags.writeable=False
        return cls(c,b,p,float(rotation_length))

    def state(self,u):
        u=np.asarray(u,float)
        if u.ndim!=1 or self.columns.max()>=len(u) or not np.isfinite(u[self.columns]).all():raise ValueError('Invalid rigid state')
        q=u[self.columns];phi=q[3:]/self.length;B=left_jacobian(phi)/self.length
        R=Rotation.from_rotvec(phi).as_matrix();offset=R@(self.center-self.body_center)
        J=np.zeros((6,6));J[:3,:3]=np.eye(3);J[:3,3:]=-skew(offset)@B;J[3:,3:]=B
        return dict(point=self.body_center+q[:3]+offset,rotation=R,jacobian=J,phi=phi,
                    offset=offset,fit_residual_mm=0.,reference_behavior='rigid')

    def jacobian_direction(self,state,direction):
        direction=np.asarray(direction,float)
        if direction.shape!=(6,) or not np.isfinite(direction).all():raise ValueError('Finite rigid direction required')
        dB=left_jacobian_direction(state['phi'],direction[3:]/self.length)/self.length
        B=state['jacobian'][3:,3:];omega=B@direction[3:];dr=np.cross(omega,state['offset'])
        answer=np.zeros((6,6));answer[:3,3:]=-skew(dr)@B-skew(state['offset'])@dB;answer[3:,3:]=dB
        return answer


class MotorTorque:
    """Equal/opposite motor torque about the current stator-carried axis.

    A finite extension of the supplied internal motor load. Nominal physical
    torque and work-conjugate 10mm scaling are preserved. The derivative may
    be nonsymmetric away from the revolute manifold; it must not be discarded
    or replaced by the initial dead generalized force during Newton solves.
    Alignment of actual motor bodies belongs to the separate joint constraint.
    """
    def __init__(self,rotor,stator,axis,torque_Nmm):
        if not isinstance(rotor,RigidPort) or not isinstance(stator,RigidPort):raise ValueError('Rigid driver ports required')
        if np.intersect1d(rotor.columns,stator.columns).size:raise ValueError('Distinct motor bodies required')
        axis=np.array(axis,float,copy=True)
        if axis.shape!=(3,) or not np.isfinite(np.r_[axis,torque_Nmm]).all() or abs(np.linalg.norm(axis)-1)>1e-10:
            raise ValueError('Unit measured motor axis and finite signed torque required')
        axis.flags.writeable=False;self.axis=axis;self.torque=float(torque_Nmm);self.rotor=rotor;self.stator=stator
        self.columns=np.union1d(rotor.columns,stator.columns)
        self.ir=np.searchsorted(self.columns,rotor.columns);self.is_=np.searchsorted(self.columns,stator.columns)

    def evaluate(self,u):
        a=self.rotor.state(u);b=self.stator.state(u);n=b['rotation']@self.axis;moment=self.torque*n
        A=a['jacobian'][3:];B=b['jacobian'][3:]
        force=np.zeros(len(self.columns));force[self.ir]=A.T@moment;force[self.is_]=-B.T@moment
        def product(d):
            d=np.asarray(d,float)
            if d.shape!=self.columns.shape or not np.isfinite(d).all():raise ValueError('Finite motor load direction required')
            da=d[self.ir];db=d[self.is_];dm=self.torque*np.cross(B@db,n)
            dA=self.rotor.jacobian_direction(a,da)[3:];dB=self.stator.jacobian_direction(b,db)[3:]
            result=np.zeros_like(force);result[self.ir]=dA.T@moment+A.T@dm;result[self.is_]=-dB.T@moment-B.T@dm
            return result
        tangent=np.column_stack([product(e) for e in np.eye(len(force))])
        return dict(columns=self.columns.copy(),generalized_force_N=force,jacobian_N_per_mm=tangent,
                    physical_moments_Nmm=[moment,-moment],current_axis=n,
                    angular_alignment_error=float(np.linalg.norm(np.cross(a['rotation']@self.axis,n))),
                    scope='Finite motor virtual work; not an equilibrium or engagement certificate')
