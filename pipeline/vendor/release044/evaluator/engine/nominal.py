"""Pure decisions on evaluator measurements, never directly on designer claims.

Minimum engagement 1D is inherited from installed_threads.py. Zero bottom gap
means no penetration under an ideal static model, not a manufacturing allowance.
Fit sign uses CAD measurement tolerance only; no printer compensation is invented.
"""
import math
from outcomes import answer, unavailable
EPS=1e-5

def finite(*xs):
    if not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in xs):
        raise ValueError('Nonfinite evaluator measurement')

def fit_compatibility(hole_mm,shaft_mm,engagement_mm,model='nominal_interference'):
    finite(hole_mm,shaft_mm,engagement_mm)
    if min(hole_mm,shaft_mm)<=0:raise ValueError('Invalid measured diameter')
    if model!='nominal_interference':
        return unavailable('PIPELINE_GAP','fit_compatibility',{'model':model,'reason':'No registered compatibility model'})
    gap=hole_mm-shaft_mm
    ok=gap<=EPS and engagement_mm>EPS
    return answer('YES' if ok else 'NO','fit_compatibility',dict(
        hole_mm=hole_mm,shaft_mm=shaft_mm,diametral_gap_mm=gap,engagement_mm=engagement_mm,
        rule='Nonpositive nominal clearance and positive axial engagement',
        grants_fixed_attachment=False,
        limits='Compatibility only. Does not prove interference capacity, axial retention or printable strain.'))

def nominal_receiver(thread,measured_diameter_mm,measured_depth_mm,insert_length_mm,through):
    finite(measured_diameter_mm,measured_depth_mm,insert_length_mm)
    if not isinstance(through,bool):raise ValueError('Through flag must be boolean')
    diameter={'M2':2.,'M3':3.}.get(thread)
    ok=diameter is not None and abs(measured_diameter_mm-diameter)<=EPS and insert_length_mm+EPS>=diameter and measured_depth_mm+EPS>=insert_length_mm
    return answer('YES' if ok else 'NO','nominal_receiver',dict(thread=thread,
        diameter_mm=measured_diameter_mm,depth_mm=measured_depth_mm,insert_length_mm=insert_length_mm,
        through=through,minimum_engagement='1D, inherited nominal policy',
        rule='Nominal M2/M3 receiver, insert engagement within measured cylinder; no STI or coil requirement',
        grants_pullout_capacity=False))

def thread_engagement(screw_thread,receiver_thread,screw_interval,receiver_interval,bottom=None):
    finite(*screw_interval,*receiver_interval)
    if screw_interval[1]<=screw_interval[0] or receiver_interval[1]<=receiver_interval[0]:raise ValueError('Invalid measured interval')
    if bottom is not None:finite(bottom)
    d={'M2':2.,'M3':3.}.get(screw_thread)
    overlap=max(0,min(screw_interval[1],receiver_interval[1])-max(screw_interval[0],receiver_interval[0]))
    # Coordinate increases from entrance toward bottom, irrespective of world axis.
    gap=None if bottom is None else bottom-screw_interval[1]
    ok=d is not None and screw_thread==receiver_thread and overlap+EPS>=d and (gap is None or gap>=-EPS)
    return answer('YES' if ok else 'NO','thread_engagement',dict(overlap_mm=overlap,bottom_gap_mm=gap,
        screw_thread=screw_thread,receiver_thread=receiver_thread,minimum_mm=d,
        limits='Installed nominal thread; no tightening/preload/pullout capacity certificate.'))

# Exact canonical identifiers are required by registered-naming-criterion-zero-v1.
# No alias, prefix stripping, case folding or numeric size guessing.
def driver_compatibility(drive_id,tool_id,submitted_envelope,library):
    from naming_policy import driver_result
    invalid=driver_result(dict(drive_id=drive_id,tool_id=tool_id),library)
    if invalid:return invalid
    canonical=drive_id
    ref=library[tool_id]
    fields=('tip_radius_mm','tip_length_mm','shaft_radius_mm','shaft_length_mm','handle_radius_mm','handle_length_mm')
    if any(k not in submitted_envelope or k not in ref for k in fields):
        return unavailable('SUBMISSION_ERROR','driver_compatibility',{'reason':'Incomplete tool envelope'})
    finite(*(submitted_envelope[k] for k in fields))
    ok=canonical==tool_id and all(submitted_envelope[k]+EPS>=ref[k] for k in fields)
    return answer('YES' if ok else 'NO','driver_compatibility',dict(drive_id=drive_id,canonical_drive_id=canonical,tool_id=tool_id,
        minimum_envelope=ref,submitted_envelope=submitted_envelope,
        limits='Compatibility/conservativeness only; complete approach/work/withdrawal collision is separate.'))
