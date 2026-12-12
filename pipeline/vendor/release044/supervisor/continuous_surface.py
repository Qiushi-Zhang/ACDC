"""Conservative advancement of whole boundaries along explicit rigid paths.

The path is a candidate, not an equilibrium solution or a new mechanical
restraint. A distance/velocity bound covers every time in each accepted step,
not just sampled endpoints. Near contact is deliberately NOT called contact.
The boundary oracle and an explicit numerical error allowance are retained;
this is a numerical certificate, not interval-arithmetic CAD certification.
"""
from dataclasses import dataclass
import time
import numpy as np
from scipy.spatial.transform import Rotation
from .whole_surface import distance


@dataclass(frozen=True)
class RigidPath:
    reference: np.ndarray
    origin: np.ndarray
    angular_velocity: np.ndarray
    linear_velocity: np.ndarray
    speed_bound: float

    @classmethod
    def bind(cls,triangles,origin=(0.,0.,0.),angular_velocity=(0.,0.,0.),linear_velocity=(0.,0.,0.)):
        x=np.array(triangles,float,copy=True);o=np.array(origin,float,copy=True)
        w=np.array(angular_velocity,float,copy=True);v=np.array(linear_velocity,float,copy=True)
        if x.ndim!=3 or x.shape[1:]!=(3,3) or not len(x):raise ValueError('Complete nonempty triangle boundary required')
        if any(a.shape!=(3,) for a in (o,w,v)) or not np.isfinite(np.r_[x.ravel(),o,w,v]).all():
            raise ValueError('Finite constant-axis rigid trajectory required')
        # The reference bounding box covers every affine triangle. Convexity
        # bounds rotational speed over that box by its eight corners. This
        # deliberately conservative bound can also be reused for exact CAD
        # ONLY after independently proving that the CAD lies in this box.
        lo=x.min(axis=(0,1))-1e-9;hi=x.max(axis=(0,1))+1e-9
        corners=np.array([[lo[i] if bit[i]==0 else hi[i] for i in range(3)]
                          for bit in np.ndindex(2,2,2)])
        speed=float(np.linalg.norm(np.cross(w,corners-o),axis=1).max()+np.linalg.norm(v))
        speed=np.nextafter(speed,np.inf) if speed else 0.
        for a in (x,o,w,v):a.flags.writeable=False
        return cls(x,o,w,v,speed)

    def at(self,parameter):
        if not np.isfinite(parameter):raise ValueError('Finite path parameter required')
        Q=Rotation.from_rotvec(self.angular_velocity*parameter).as_matrix()
        return (self.reference-self.origin)@Q.T+self.origin+self.linear_velocity*parameter

    def specification(self):
        return dict(origin_mm=self.origin.tolist(),angular_velocity_rad_per_parameter=self.angular_velocity.tolist(),
                    linear_velocity_mm_per_parameter=self.linear_velocity.tolist(),speed_bound_mm_per_parameter=self.speed_bound,
                    reference_box_mm=[(self.reference.min(axis=(0,1))-1e-9).tolist(),(self.reference.max(axis=(0,1))+1e-9).tolist()])


def advance(a,b,until,deadline,*,approach_mm=1e-6,error_allowance_mm=1e-9,max_steps=256,max_pairs=2000000):
    """Certify a separated boundary prefix, stopping short of possible contact.

    d(t+s) >= d(t) - (v_a+v_b)*s. Every accepted interval therefore has a
    strictly positive lower bound after the explicit distance-error allowance.
    Whole-solid containment at t=0 is a SEPARATE obligation. No contact force,
    material law, closure of other joints or physical trajectory is inferred.
    """
    if not isinstance(a,RigidPath) or not isinstance(b,RigidPath):raise ValueError('Bound rigid paths required')
    if not np.isfinite([until,deadline,approach_mm,error_allowance_mm]).all() or until<=0 or error_allowance_mm<=0 or approach_mm<=4*error_allowance_mm:
        raise ValueError('Positive finite interval and separated numerical tolerances required')
    if not isinstance(max_steps,int) or max_steps<1:raise ValueError('Positive step cap required')
    speed=(a.speed_bound+b.speed_bound)*(1+1e-12);t=0.;trace=[];intervals=[];status='STEP_LIMIT'
    for _ in range(max_steps):
        if time.monotonic()>=deadline:raise TimeoutError('Continuous whole-boundary deadline')
        r=distance(a.at(t),b.at(t),deadline,max_pairs=max_pairs,margin_mm=error_allowance_mm)
        d=r['minimum_boundary_distance_mm']
        trace.append(dict(parameter=t,distance_mm=d,closest_triangle_pair=r['closest_triangle_pair'],
                          all_boundary_pairs_covered=r['all_boundary_triangle_pairs_covered'],tested_triangle_pairs=r['tested_triangle_pairs']))
        if d<=approach_mm:
            status='APPROACH_TOLERANCE_REACHED';break
        if t>=until:
            status='SEPARATED_THROUGH_REQUESTED_INTERVAL';break
        step=until-t if speed==0 else min(until-t,.8*(d-error_allowance_mm)/speed)
        if step<=0 or t+step<=t:status='PARAMETER_RESOLUTION_LIMIT';break
        endpoint=min(until,t+step);lower=d-error_allowance_mm-speed*(endpoint-t)
        if lower<=0:raise ArithmeticError('Invalid positive separation interval')
        intervals.append(dict(begin=t,end=endpoint,lower_boundary_distance_mm=lower,source_distance_mm=d))
        t=endpoint
    # If the final loop produced an interval without evaluating its endpoint,
    # it still has a positive lower bound, but no endpoint witness is invented.
    return dict(status=status,trace=trace,intervals=intervals,
        covered_until=intervals[-1]['end'] if intervals else 0.,
        last_evaluated_parameter=trace[-1]['parameter'],requested_until=until,
        relative_speed_bound_mm_per_parameter=speed,error_allowance_mm=error_allowance_mm,approach_mm=approach_mm,
        paths=[a.specification(),b.specification()],initial_containment_checked=False,
        actual_contact_proved=False,loaded_assembly_solved=False,physical_strength=None)


def verify_prefix(result):
    """Replay only the time-cover arithmetic; oracle geometry needs own audit."""
    v=result['relative_speed_bound_mm_per_parameter'];eps=result['error_allowance_mm']
    if not np.isfinite([v,eps]).all() or v<0 or eps<=0:raise ValueError('Invalid speed/error bound')
    observations={r['parameter']:r for r in result['trace']};end=0.
    for row in result['intervals']:
        if row['begin']!=end or not row['end']>end:raise ValueError('Continuous path coverage has a gap')
        r=observations[row['begin']]
        if not r['all_boundary_pairs_covered'] or row['source_distance_mm']!=r['distance_mm']:raise ValueError('Unbound boundary observation')
        lower=r['distance_mm']-eps-v*(row['end']-row['begin'])
        if not np.isfinite(lower) or lower<=0 or abs(row['lower_boundary_distance_mm']-lower)>1e-14*max(1.,abs(lower)):
            raise ValueError('Invalid continuous separation lower bound')
        end=row['end']
    if end!=result['covered_until'] or end>result['requested_until']:raise ValueError('Invalid final coverage')
    return True
