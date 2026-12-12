"""Local measured access for an explicit external countersunk mounting mate.

The screw and mating plate are separate analysis/fixture geometry, never added
to design CAD. This certifies one nominal mounting procedure's geometry, not
mount strength, insert retention, external fixture holding or whole A3 coverage.
"""
from common import finding
from tool_access import validate_paths,vector


def operations(plan,design,fixtures,fixture_materials,metadata,procurement,tools,fits):
    """Evaluate optional explicit external mates without modifying design bodies.

    Source-backed dimensions must include the external screw occurrence; fixture
    identity/material and a nominal thread label alone cannot satisfy that check.
    """
    rows=[];requests=plan.get('external_mounts',[])
    from mounting_contract import validate as validate_mounting
    contract=validate_mounting(plan,set(design),set(fixtures),
        [r.get('interface_id') for r in fits.get('interfaces',[]) if isinstance(r,dict) and isinstance(r.get('interface_id'),str)],
        set(tools.get('tools',{})),{i:len(s.Faces) for i,s in design.items()})
    if not contract['format_valid']:
        return dict(operations=[dict(**finding(False,e['reason']),field=e['field'],entry=e['entry']) for e in contract['errors']],
                    contract=contract,scope=__doc__,requires_separate_inventory_coverage=True)
    if not isinstance(requests,list):
        return dict(operations=[finding(False,'external_mounts must be a list of explicit mounting procedures')],scope=__doc__)
    for request in requests:
        if not isinstance(request,dict):
            rows.append(finding(False,'External mounting procedure must be an object'));continue
        if any(not isinstance(request.get(k),str) or not request[k] for k in ['id','interface_id','fit_id','screw','plate','insert','receiver','tool_id']):
            rows.append(finding(False,'External mounting identity and target references must be nonempty strings'));continue
        screw=request.get('screw');plate=request.get('plate');insert=request.get('insert')
        if any(i not in fixtures or i not in fixture_materials for i in [screw,plate]):
            rows.append(dict(**finding(False,'External screw and mating plate need hash-bound separate fixture geometry and nominal materials'),operation=request.get('id')));continue
        group=[r for r in requests if isinstance(r,dict) and r.get('mounting_kind')==request.get('mounting_kind')]
        names=[r.get('screw') for r in group]
        if (request.get('mounting_kind') not in ['base','output'] or any(not isinstance(i,str) or i not in fixtures for i in names)
            or len(set(names))!=len(names) or any(r.get('plate')!=plate for r in group)):
            rows.append(dict(**finding(False,'One common external mate and distinct measured screws are required for each mounting group'),operation=request.get('id'),mounting_kind=request.get('mounting_kind')));continue
        others={i:fixtures[i] for i in names if i!=screw}
        meta=dict(metadata)
        meta[screw]=dict(roles=['FASTENER'],material=fixture_materials[screw],nominal_thread=metadata.get(insert,{}).get('nominal_thread'))
        result=audit(design,{i:fixtures[i] for i in [screw,plate]},request,meta,procurement,
                     tools.get('tools',{}).get(request.get('tool_id')),fits,others)
        from assembly_environment import build
        from mounting_holders import audit as holder_audit
        state=dict(design,**{i:fixtures[i] for i in [plate,*names]})
        boundary,environment_record=build(plan,set(state))
        materials={i:m.get('material') for i,m in metadata.items()}
        materials.update(fixture_materials)
        result['holding_diagnostics']=holder_audit(request,state,materials,boundary,environment_record,
                                                   result.get('tightening_loads',{}))
        rows.append(dict(result,operation=request.get('id'),mounting_kind=request.get('mounting_kind'),
                         other_mounting_screws=sorted(others),group_screw_inventory=sorted(names)))
    return dict(operations=rows,scope=__doc__,requires_separate_inventory_coverage=True)


def audit(design, external, request, metadata, procurement, spec, fits, other_mounting_screws=None):
    from assembly import path_check
    from fastener_seating import audit as seating
    from thread_installation import audit as thread
    from screw_tool import operation as driver,working_path
    from tool_access import clearance,validate_spec
    from translation_contacts import exterior_stage
    screw=request.get('screw');plate=request.get('plate');insert=request.get('insert');body=request.get('receiver')
    context=dict(interface_id=request.get('interface_id'),receiver=body,insert=insert,screw=screw,plate=plate)
    if any(not isinstance(request.get(k),str) or not request[k] for k in ['id','interface_id','fit_id','screw','plate','insert','receiver']):
        return dict(**finding(False,'External mounting identity and target references must be nonempty strings'),**context)
    if validate_spec(spec)['status']!='PASS':return dict(validate_spec(spec),**context)
    if (len({screw,plate,insert,body})!=4 or set(external)!={screw,plate} or set(external)&set(design)
        or any(i not in design for i in [body,insert]) or any(len(s.Solids)!=1 for s in external.values())):
        return dict(**finding(False,'Distinct measured design receiver/insert and separate external screw/plate geometry are required'),**context)
    rows=[r for r in fits.get('interfaces',[]) if r.get('interface_id')==request.get('fit_id')
          and r.get('measured',{}).get('submitted',{}).get('hole_occurrence')==body
          and r.get('measured',{}).get('submitted',{}).get('shaft_occurrence')==insert]
    if len(rows)!=1 or rows[0].get('status')!='PASS':
        return dict(**finding(False,'Unique measured receiver-to-insert seat mapping is required'),**context)
    measured_face=rows[0]['measured'].get('hole_face',{})
    measured_face=measured_face.get('face') if isinstance(measured_face,dict) else measured_face
    if not isinstance(measured_face,int) or isinstance(measured_face,bool) or not 1<=measured_face<=len(design[body].Faces):
        return dict(**finding(False,'Measured receiving seat has no valid face identity'),**context)
    context.update(fit_id=request['fit_id'],seat_face_reference=f'{body}:Face{measured_face}')
    others=other_mounting_screws or {}
    if set(others)&(set(design)|set(external)):
        return dict(**finding(False,'Other mounting screw identities must be distinct from this mate and the design'),**context)
    axis=request.get('tool_axis');advance=request.get('screw_translation_path',[]);approach=request.get('plate_translation_path',[])
    entry=request.get('tool_tip_path',[]);withdraw=request.get('tool_withdrawal_tip_path',[])
    if any(not isinstance(path,list) or len(path)<2 or not all(vector(p) for p in path) or any(abs(v)>1e-7 for v in path[-1]) for path in [advance,approach]):
        return dict(**finding(False,'External screw and plate paths must end at their measured final poses'),**context)
    work=working_path(entry,advance);valid=validate_paths(entry,withdraw,axis,work)
    if valid['status']!='PASS':return dict(valid,**context)
    face_id=request.get('receiver_face')
    if not isinstance(face_id,int) or isinstance(face_id,bool) or not 1<=face_id<=len(design[body].Faces):
        return dict(**finding(False,'A valid measured receiving mounting-face reference is required'),**context)
    face=design[body].Faces[face_id-1]
    context['mount_face_reference']=f'{body}:Face{face_id}'
    if type(face.Surface).__name__!='Plane':
        return dict(**finding(False,'This external-mate adapter requires a planar mounting face'),**context)
    area=face.common(external[plate]).Area
    if area<=1e-7:return dict(**finding(False,'External mate has no positive-area contact with the referenced mounting face'),**context)
    # All submitted design bodies are present. A convenient partial assembly
    # cannot stand in for access to the completed external mounting interface.
    combined=dict(design,**external,**others);checks={}
    checks['plate_staging']=finding(exterior_stage(external[plate],approach[0],list(design.values())),
        'External mating plate requires a verified exterior starting pose')
    checks['plate_travel']=dict(**finding(True,'External mating plate approach'),pair_checks=[])
    for identity,shape in design.items():
        result=path_check(external[plate],shape,approach)
        checks['plate_travel']['pair_checks'].append(dict(result,obstacle=identity))
    travel=checks['plate_travel']['pair_checks']
    checks['plate_travel'].update(finding(all(r['status']=='PASS' for r in travel),
        'Measured external mating plate approach',any(r['finding_code']=='demonstrated_failure' for r in travel)))
    final_overlap=[dict(obstacle=i,common_volume_mm3=external[plate].common(s).Volume) for i,s in design.items()]
    checks['plate_final']=dict(**finding(all(r['common_volume_mm3']<=1e-6 for r in final_overlap),
        'External mate final pose has no unintended design overlap',any(r['common_volume_mm3']>1e-6 for r in final_overlap)),
        measurements=final_overlap,mounting_contact_area_mm2=area)
    checks['seating']=seating(combined,screw,insert,axis,metadata,procurement)
    if checks['seating'].get('status')=='PASS' and {s['body'] for s in checks['seating'].get('head_seats',[])}!={plate}:
        checks['seating']=finding(False,'Screw head must seat on the measured external mounting mate')
    operation=dict(id=request.get('id'),action='fasten',instances=[screw],translation_path=advance,tool_axis=axis)
    step=dict(path_valid=True,before={i:[0,0,0] for i in combined if i!=screw},after={i:[0,0,0] for i in combined})
    checks['screw_staging']=finding(exterior_stage(external[screw],advance[0],[s for i,s in combined.items() if i!=screw]),
        'External mounting screw requires a verified exterior starting pose')
    checks['thread_travel']=thread(operation,step,combined,checks['seating'])
    checks['driver_engagement']=driver(external[screw],screw,entry,withdraw,axis,spec,procurement,advance)
    checks['tool_travel']=clearance(combined,step['after'],[screw],entry,withdraw,axis,spec,work)
    passed=all(c['status']=='PASS' for c in checks.values())
    from fastener_loads import audit as tightening_loads
    loads=tightening_loads(combined,checks['seating'],axis,procurement)
    return dict(**finding(passed,'Measured external mounting mate, screw and driver access' if passed else 'External mounting access is not established for this procedure',
        any(c['finding_code']=='demonstrated_failure' for c in checks.values())),**context,
        checks=checks,local_mounting_access_certified=passed,tightening_loads=loads,
        installation_holding_certified=False,scope=__doc__)
