"""User-authorized nominal linear stress scoring; deformation is diagnostic.

This policy evaluates the specified linear model, not calibrated physical
strength. Invalid numerics remain unscored. Former deformation gates are kept
as explicit warnings and never alter material utilization or computed fields.
"""
import math
from config import STRESS_SCORING_POLICY

def decide(numerical_valid,utilization,max_rotation,max_elastic_fraction,torque_Nm):
    values=(utilization,max_rotation,max_elastic_fraction,torque_Nm)
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in values):
        raise ValueError('Finite nominal stress and deformation quantities required')
    if any(v<0 for v in values[:3]) or torque_Nm==0:
        raise ValueError('Invalid nominal stress/deformation magnitude or torque')
    full_regime=max_rotation<.1 and max_elastic_fraction<.05
    warnings=[]
    for code,value,threshold in [('BODY_ROTATION',max_rotation,.1),
                                 ('ELASTIC_DISPLACEMENT_SPAN_FRACTION',max_elastic_fraction,.05)]:
        if value>=threshold:
            warnings.append(dict(code=code,value=value,diagnostic_threshold=threshold,
                blocks_nominal_score=False,reason='Outside former small-deformation guard; physical accuracy is not calibrated'))
    result=dict(numerical_valid=bool(numerical_valid),full_load_within_linear_regime=full_regime,
      first_allowable_input_torque_Nm=torque_Nm/utilization if utilization>0 else None,
      failure_demonstration=None,score=None,scoring_policy=STRESS_SCORING_POLICY,
      decision_basis='NOMINAL_LINEAR_STRESS',regime_warnings=warnings,
      deformation_limits_are_diagnostic_only=True,physical_strength_certified=False,
      calibration_required=True,full_load_max_utilization=utilization)
    if not numerical_valid:result['status']='NUMERICAL_ERROR';return result
    if utilization<=1:
        result['status']='PASS';result['score']=8.77
        return result
    # Preserve the previous scaled-load diagnostic for comparability. The
    # new nominal verdict uses full-load utilization, regardless of this flag.
    factor=min(1.,1.01/utilization)
    in_regime=factor*max_rotation<.1 and factor*max_elastic_fraction<.05
    result['failure_demonstration']=dict(load_scale=factor,input_torque_Nm=factor*torque_Nm,
      max_utilization=factor*utilization,max_rotation_rad=factor*max_rotation,
      max_elastic_displacement_span_fraction=factor*max_elastic_fraction,within_linear_regime=in_regime,
      derivation='Exact homogeneity of the same linear system; all interface force signs are unchanged',
      scope='Nominal linear overload diagnostic; not calibrated physical failure',physical_failure_certified=False)
    result['status']='FAIL';result['score']=0.
    return result
