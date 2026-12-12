"""Designer-facing failure evidence, separate from the full audit report.

No repair prescriptions, hidden assumptions or invented engineering verdicts.
The full structured findings remain available for less common failure details.
"""
import json
from pathlib import Path

FILES={'HC-05':'torque_result','AS-01':'assembly_result','MF-01':'manufacturing_result',
       'RS-01':'rotational_support_result','FIT-01':'fit_result','SRC-01':'procurement_result'}
CHILDREN=('checks','tests','interfaces','items','part_results','operations','pair_checks','joints','tool_checks','load_cases','bodies')
RESULT_CHILDREN=('attachment_records','fit_screen','fastener_diagnostics','thread_installation','press_installation','press_reactions','press_actuation','press_release','release_support','receiver_support','handling_grasps','local_grasp','capacity','force_screen','travel','path','approach_path','engagement','initial_engagement','final_engagement','thread')
IDS=('part_id','instance_id','interface_id','item_id','bearing_id','joint_id','operation','insert','receiver','obstacle','id')
METRICS=('cad_mm','catalog_mm','dimension','wall_witness_min_mm','support_extrusion_filament_mm',
         'common_volume_mm3','allowable_common_volume_mm3','translation_mm','diametral_clearance_mm','unwanted_dof','missing','invalid_moves',
         'unknown_references','missing_group_members','disconnected_groups','unverified_rigid_groups','missing_certificates','incomplete_joints','wrong_final_pose','never_installed','expected_offset_mm','submitted_offset_mm',
         'engagement_mm','minimum_mm','measured_mm','candidate_inserts','tip_contacts','interferences','hoop_MPa','allowable_MPa','force_upper_N','press_force_N',
         'required_force_N','required_moment_Nmm','normal_force_per_jaw_limit_N','friction_coefficient','failed_case',
         'tipping_margin_mm','required_margin_mm','threaded_hole_representation',
         'catalog_interval_mm','comparison_allowance_mm','final_land_mm','axial_capacity_N','center_axis_offset_mm',
         'faces','evidence_file','owner_group','unconnected_components','force_residual_N','moment_residual_Nmm')

def label(code):
    return {'demonstrated_failure':'demonstrated failure',
            'missing_evidence':'not established',
            'benchmark_rejection':'evaluation unavailable'}.get(code,'not established')

def leaves(row,context=''):
    """Only result branches; do not traverse submitted declarations as verdicts."""
    if not isinstance(row,dict):return []
    # A passed obligation can retain partial-stage provenance whose pending
    # items were discharged by the enclosing conjunction. Those are audit
    # details, not current failure causes. Unresolved parent obligations remain
    # explicit failed branches and are still reported.
    if row.get('status')=='PASS':return []
    own=next((str(row[k]) for k in IDS if row.get(k)),context)
    if row.get('obstacle'):
        own=(context+': ' if context else '')+' / '.join([*map(str,row.get('moving_instances',[])),str(row['obstacle'])])
    if row.get('receiver'):own=str(row['receiver'])+(' / '+str(row['male']) if row.get('male') else '')
    if row.get('screw') and row.get('insert'):own=str(row['screw'])+' / '+str(row['insert'])
    if row.get('groups'):own=' / '.join(row['groups'])
    children=[]
    for key in CHILDREN:
        value=row.get(key,[])
        if isinstance(value,dict):children.extend((str(k),v)for k,v in value.items())
        elif isinstance(value,list):children.extend((own,v)for v in value)
    for key in RESULT_CHILDREN:
        if isinstance(row.get(key),dict):children.append((own,row[key]))
    for reason in row.get('pending',[]):
        if isinstance(reason,str):children.append((own,dict(status='FAIL',finding_code='missing_evidence',reason=reason)))
    for issue in row.get('missing_evidence',[]):
        if isinstance(issue,dict) and issue.get('reason'):
            children.append((own,dict(issue,status='FAIL',finding_code='missing_evidence')))
    for witness in row.get('witnesses',[]):
        if isinstance(witness,dict) and row.get('status')=='FAIL':
            children.append((own,dict(witness,status='FAIL',finding_code=row.get('finding_code'),reason=row.get('reason','Recorded failure witness'))))
    found=[]
    for name,child in children:found.extend(leaves(child,(own+': '+name)if own and name!=own else name))
    if found:return found
    if row.get('status')!='FAIL':return []
    details={k:row[k]for k in METRICS if row.get(k) is not None and row.get(k)!=[]}
    reason=row.get('reason','No certificate returned').rstrip('.')
    if reason=='Exact permitted-supplier product URL and selected SKU':
        reason='A verifiable permitted-supplier product URL and selected SKU were not established'
    if details.get('support_extrusion_filament_mm',0)>0:
        reason='Automatic slicing requires support material; this criterion requires zero support extrusion'
    if 'No hole/shaft interpretation' in reason:
        reason='Non-cylindrical fit is outside the current fit adapter coverage'
    if 'wall_witness_min_mm'in details:
        details['required_wall_mm']=.8
        reason='Measured wall below minimum'if row.get('finding_code')=='demonstrated_failure'else'Complete seat-wall thickness is not certified'
    if reason=='Measured press-fit entry and positive seat land':reason='No verified entry geometry and positive land for the specified press fit'
    if reason=='Declared offset compared with actual diametral clearance':reason='Declared fit offset does not match measured diametral clearance within the 0.02 mm screen'
    return [(own,label(row.get('finding_code')),reason,details)]

def compact(value):
    if isinstance(value,float):
        rounded=round(value,5)
        # Keep small nonzero thresholds/witnesses distinct from exact zero.
        return float(format(value,'.5g')) if value and rounded==0 else rounded
    if isinstance(value,list):return [compact(x)for x in value]
    if isinstance(value,dict):return {k:compact(v)for k,v in value.items()}
    return value

def evidence(run,key,row):
    """Follow explicit reused-check dependencies, including older report layouts."""
    filename=FILES.get(key)
    data=json.loads((run/(filename+'.json')).read_text()) if filename and (run/(filename+'.json')).exists() else row
    if key=='AS-01':
        a4=data.get('checks',{}).get('A4',{})
        path=run/'fit_result.json'
        if a4.get('status')=='FAIL' and 'reused' in a4.get('reason','').lower() and path.exists():
            a4['fit_screen']=json.loads(path.read_text())
    if key=='RS-01':
        r6=data.get('checks',{}).get('R6',{})
        if r6.get('status')=='FAIL' and 'reused' in r6.get('reason','').lower():
            r6['checks']={k:evidence(run,k,{}) for k in ['AS-01','FIT-01'] if (run/(FILES[k]+'.json')).exists()}
    return data

def render(result,run):
    run=Path(run)
    lines=[f"Score {result['score']:.4f}/100. Scoped feasible: {result['scoped_feasible']}.",
           'Zero-point criteria and failed mandatory gates:']
    for row in result['criteria']:
        zero_objective=row['id'].startswith('SO-') and row.get('score_contribution')==0
        if row['status']=='PASS' and not zero_objective:continue
        key=row['id'];filename=FILES.get(key);data=row
        if zero_objective and row['status']=='PASS':
            metric,cutoff={'SO-MASS':('mass_g',281),'SO-DIAMETER':('diameter_mm',70),'SO-HEIGHT':('height_mm',50)}.get(key,(None,None))
            lines.append(f'\n{key} — 0 points; scoring threshold.')
            value=result.get('measurements',{}).get(metric)
            if value is not None and cutoff is not None:
                lines.append(f'- {metric}: {compact(value)}; the score reaches zero at {cutoff} or above.')
            else:lines.append('- '+row['reason'])
            continue
        data=evidence(run,key,row)
        score='mandatory gate failed'if key in ['RS-01','SRC-01','FIT-01']else f"{row['score_contribution']:g} points"
        lines.append(f"\n{key} — {score}; {label(row.get('finding_code'))}.")
        if key=='HC-05' and data.get('solver',{}).get('analysis_valid'):
            setup=run/'analysis_setup.json'
            part=data.get('failing_component')or(Path(json.loads(setup.read_text()).get('spec',{}).get('step','unknown')).stem if setup.exists() else 'component')
            failed=[c for c in data['solver'].get('cases',[])if c.get('status')=='FAIL']
            if failed:
                worst=max(failed,key=lambda c:c.get('max_utilization',0))
                lines.append(f"- {part}: {worst.get('governing_mode')} utilization {worst.get('max_utilization'):.4g} exceeds 1, torque sign {worst.get('torque_sign')}; location mm {compact(worst.get('governing_location_mm'))}. Strength criterion requires every required component to pass both signs.")
                continue
        findings=leaves(data)
        if not findings:findings=[('',label(row.get('finding_code')),row['reason'],{})]
        # Keep distinct causal reasons; group repeated bodies, rather than print
        # hundreds of copies or suppress occurrence coverage silently.
        grouped={}
        for owner,kind,reason,metrics in findings:
            signature=(kind,reason,json.dumps(compact(metrics),sort_keys=True))
            grouped.setdefault(signature,[]).append(owner)
        ordered=sorted(grouped.items(),key=lambda item:item[0][0]!='demonstrated failure')
        for (kind,reason,metrics),owners in ordered[:5]:
            owners=list(dict.fromkeys(x for x in owners if x));context=', '.join(owners[:8])
            if len(owners)>8:context+=f' (+{len(owners)-8} more in {filename}.json)'
            detail='' if metrics=='{}' else ' '+metrics
            lines.append(f"- {context+': ' if context else ''}{kind}: {reason}.{detail}")
        if len(ordered)>5:lines.append(f'- {len(ordered)-5} additional distinct unresolved/failing checks are listed in {filename or "eval_result"}.json.')
        if key=='SRC-01':
            diagnostics=[]
            for item in data.get('items',[]):
                if item.get('status')=='PASS':continue
                detail=item.get('source_diagnostics',{})
                issues=detail.get('missing_fields') or detail.get('limitations') or []
                if issues:diagnostics.append(str(item.get('item_id'))+': '+str(detail.get('retrieval_status') or 'source evidence')+'; '+json.dumps(compact(issues),ensure_ascii=False))
            for detail in diagnostics[:5]:lines.append('- Supplier evidence — '+detail)
            if len(diagnostics)>5:lines.append('- Further product-specific source diagnostics: procurement_result.json.')
        if key=='SRC-01' and row.get('finding_code')=='missing_evidence':
            lines.append('- Unavailable product evidence does not establish that the product is absent.')
    if len(lines)==2:lines.append('None.')
    return '\n'.join(lines)+'\n'
