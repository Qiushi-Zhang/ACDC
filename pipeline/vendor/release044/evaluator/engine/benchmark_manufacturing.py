"""Pinned slicer/layer screen with execution failures separated from NO."""
from outcomes import answer,unavailable

def evaluate(ctx,args):
    import json
    from pathlib import Path
    from common import command
    from execution import write
    man=ctx['documents']['design_manifest.json']
    printed=[r for r in man['instances'] if 'CUSTOM_PRINTED' in r['roles']]
    wrong=[r['instance_id'] for r in printed if r['material']!='PLA']
    if wrong:return answer('NO','manufacturing',dict(reason='Printed material must be PLA',instances=wrong))
    if not printed:return answer('YES','manufacturing',dict(printed_occurrences=[],reason='No printed product parts'))
    inventory=ctx['job_results'].get('inventory')
    if not inventory or inventory['status']!='DECIDED':
        return unavailable('EXECUTION_ERROR','manufacturing',dict(reason='Validated mesh inventory unavailable'))
    # Only declared custom printed parts go through the slicer. A material label
    # alone must not turn a purchased component into an exempt custom part.
    manifest=ctx['output']/'manufacturing_manifest.json';write(manifest,dict(instances=printed))
    command([Path(__file__).with_name('manufacturing_driver.py'),ctx['output'],manifest],ctx['output']/'manufacturing_driver.log',timeout=6000,
            extra_env={'PYTHONHOME':'','PYTHONEXECUTABLE':'','LD_LIBRARY_PATH':'','LD_PRELOAD':'','QT_PLUGIN_PATH':''})
    result=json.loads((ctx['output']/'manufacturing_result.json').read_text())
    return classify(result,printed)

def classify(result,printed):
    rows=result.get('part_results',[])
    if {r['instance_id'] for r in rows}!={r['instance_id'] for r in printed} or len(rows)!=len(printed):
        return unavailable('EXECUTION_ERROR','manufacturing',dict(reason='Incomplete manufacturing occurrence coverage',result=result))
    incomplete=[];failures=[]
    for r in rows:
        if not r.get('slice_summary',{}).get('slicing_succeeded'):
            incomplete.append(dict(instance=r['instance_id'],reason='Slicer produced no usable layer certificate'));continue
        if r.get('mesh_volume_relative_error',1)>.01:
            incomplete.append(dict(instance=r['instance_id'],reason='Mesh differs materially from STEP volume'));continue
        required=['bed_envelope_pass','bed_contact_area_mm2','com_projection_in_contact_hull',
                  'layers_checked','unanchored_component_count','components_without_extrusion_count',
                  'unresolved_bridge_count','support_extrusion_filament_mm','raft_extrusion_filament_mm']
        if any(k not in r for k in required):
            incomplete.append(dict(instance=r['instance_id'],reason='Layer measurement missing'));continue
        if r['unresolved_bridge_count']:
            incomplete.append(dict(instance=r['instance_id'],reason='Bridge certificate unresolved',kind='ANALYSIS_GAP'))
        if not (r['bed_envelope_pass'] and r['bed_contact_area_mm2']>=1 and r['com_projection_in_contact_hull']
           and r['layers_checked']>0 and r['unanchored_component_count']==0
           and r['components_without_extrusion_count']==0 and r['support_extrusion_filament_mm']==0
           and r['raft_extrusion_filament_mm']==0):failures.append(r['instance_id'])
    evidence=dict(result=result,demonstrated_nominal_screen_failures=failures,incomplete=incomplete,
                  scope='Pinned orientation/slicing and nominal layer screen; no print strength claim')
    from partial_credit import manufacturing_units
    evidence['occurrence_results']=manufacturing_units(printed,result)
    # A verified failure of a necessary condition disproves conjunction.
    # Preserve unknown bridge subchecks verbatim; they are not assigned NO.
    # Missing execution, mesh or measurement evidence still blocks this route.
    if incomplete:
        if failures and all(x.get('kind')=='ANALYSIS_GAP' for x in incomplete):
            evidence['decision_rule']='Verified necessary-condition failure decides overall NO; unresolved bridge subchecks remain unknown'
            evidence['all_subchecks_resolved']=False
            return answer('NO','manufacturing',evidence)
        return unavailable('PIPELINE_GAP','manufacturing',evidence)
    return answer('NO' if failures else 'YES','manufacturing',evidence)
