"""Conservative capability isolation. Never infer a passing physical result."""
STRUCTURAL={'bearing_support','transmission','all_component_static_strength','assembly_translation','assembly_tools'}
ASSEMBLY={'assembly_translation','assembly_tools','all_component_static_strength'}
SUPPORT={'bearing_support','transmission','all_component_static_strength'}

def affected(gap):
    path=gap.get('path','')
    if path.startswith('assembly_plan.json/operations'):
        return ASSEMBLY
    if path.startswith('structural_interfaces.json/connections'):
        return STRUCTURAL
    if path.startswith('operating_kinematics.json'):
        return SUPPORT|ASSEMBLY|{'operating_kinematics','joint_realization','metrics'}
    if path.startswith('rotational_support.json'):
        return SUPPORT
    # Unmapped requests are still global; do not assume their dependency scope.
    return None

def blockers(compiled,job):
    return [g for g in compiled.get('capability_errors',[])
            if affected(g) is None or job['method'] in affected(g)]

def can_attempt(compiled):
    return (compiled.get('status')=='READY' or
            compiled.get('status')=='CAPABILITY_ERROR' and not compiled.get('issues') and
            any(not blockers(compiled,j) for j in compiled.get('jobs',[])))

def blocked_row(job,gaps):
    return dict(id=job['id'],method=job['method'],source_path=job['source_path'],
        status='EVALUATOR_ERROR',verdict=None,elapsed_seconds=0,
        reason='Unsupported capability required by this obligation',
        evidence=dict(category='PIPELINE_GAP',verdict=None,predicate=job['method'],
                      evidence=dict(capability_errors=gaps,measured=False)))
