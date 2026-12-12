"""Reuse unchanged nominal predicates with honest error/coverage classification."""
import bootstrap
bootstrap.activate()
from outcomes import answer,unavailable
def envelope(shapes,manifest):
    from envelope_check import check_shape,assess
    inventory={'parts':[{'instance_id':n,'envelope_limit':check_shape(s)} for n,s in sorted(shapes.items())]}
    result=assess(inventory,manifest)
    if not result.get('complete_geometry_coverage'):
        return unavailable('EXECUTION_ERROR','envelope',{'legacy_result':result,'inventory':inventory,
            'reason':'Incomplete geometry measurement; preserve any violation witness without claiming complete evaluation'})
    if result.get('status')=='PASS' and result.get('finding_code')=='verified_pass':return answer('YES','envelope',{'legacy_result':result})
    if result.get('finding_code')=='demonstrated_failure':return answer('NO','envelope',{'legacy_result':result})
    return unavailable('EXECUTION_ERROR','envelope',{'legacy_result':result})
