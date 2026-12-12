"""Small prospective assembly path under explicit ideal tooling assumptions.

Advanced force/grasp/reaction prototypes remain separately available in assembly.py.
This module never calls those prototypes or a model. Geometry and evidence still
decide all measured obligations. See the versioned scope included in each result.
"""
import sys,math
from pathlib import Path
import FreeCAD as A,Part
from common import ROOT,read,write,finding,sha
from assembly import check_motion,shifted
from assembly_sequence import trace,required_connections

def conjunction(rows,reason):
    return dict(**finding(all(r.get('status')=='PASS' for r in rows),reason,
        any(r.get('finding_code')=='demonstrated_failure' for r in rows)),checks=rows)

def mating_seats(connections,parts,fits,kinematics,metadata):
    rows=[];fitrows={r.get('interface_id'):r for r in fits.get('interfaces',[])}
    meshes={frozenset([p,s[member]]) for s in kinematics.get('stages',[]) for p in s.get('planets',[]) for member in ['sun','ring'] if member in s}
    for c in connections:
        if c.get('mechanism')=='supplied_motor' and any(metadata.get(i,{}).get('material')=='supplied_motor' for i in [c.get('a'),c.get('b')]):continue
        if c.get('mechanism')=='gear_mesh':
            measured=kinematics.get('valid') is True and frozenset([c.get('a'),c.get('b')]) in meshes
            rows.append(dict(connection_id=c['id'],**finding(measured,'Corresponding independently measured gear engagement reused' if measured else 'No measured gear engagement for these connection endpoints')));continue
        refs=c.get('fit_ids',[])
        if refs:
            checks=[]
            for ref in refs:
                fit=fitrows.get(ref);declared=(fit or {}).get('measured',{}).get('submitted',{})
                if fit is None or {declared.get('hole_occurrence'),declared.get('shaft_occurrence')}!={c.get('a'),c.get('b')}:
                    checks.append(finding(False,'Referenced measured fit does not identify these connection endpoints',interface_id=ref))
                else:checks.append(fit)
            rows.append(dict(connection_id=c['id'],**conjunction(checks,'Referenced measured nominal fit seats')));continue
        checks=[]
        for pair in c.get('mating_faces',[]):
            try:
                faces=[]
                for ref in pair:
                    body,index=ref.rsplit(':Face',1);faces.append(parts[body].Faces[int(index)-1])
                if len(faces)!=2:raise ValueError('Pair required')
                area=faces[0].common(faces[1]).Area
                checks.append(finding(area>1e-7,'Measured positive-area final mating seat' if area>1e-7 else 'Declared final mating faces have no positive-area seat; a measured fit adapter is required',contact_area_mm2=area))
            except (ValueError,KeyError,IndexError) as error:checks.append(finding(False,'Invalid mating face reference: '+str(error)))
        if not checks:checks.append(finding(False,'Measured mating faces or fit references required'))
        rows.append(dict(connection_id=c['id'],**conjunction(checks,'Actual final mating geometry')))
    return rows

def insert_engagement(op,step,parts,metadata,procurement,spec):
    """Nominal threaded mandrel travels through the actual full insert bore."""
    from fastener_seating import source_values
    from translation_contacts import interval
    from tool_access import validate_paths
    from screw_tool import working_path
    ids=op.get('instances',[]);axis=op.get('tool_axis',[])
    if len(ids)!=1 or ids[0] not in parts or len(axis)!=3 or math.hypot(*axis)<1e-12:
        return finding(False,'One actual insert and a nonzero driver axis are required')
    identity=ids[0];meta=metadata[identity];nominal=meta.get('nominal_thread')
    if 'INSERT' not in meta.get('roles',[]) or nominal not in ['M2','M3']:
        return finding(False,'Known M2/M3 insert occurrence required',insert=identity)
    dims=source_values(procurement,identity,['diameter','length','thread_pitch'])
    if dims is None:return finding(False,'Selected insert diameter, installed length and pitch evidence missing',insert=identity)
    diameter=float(nominal[1:]);direction=A.Vector(*axis);direction.normalize()
    if abs(dims['diameter']-diameter)>1e-5:return finding(False,'Catalog nominal thread differs from declared insert',True,insert=identity)
    shape=shifted(parts[identity],step['after'][identity]);bores=[]
    for face in shape.Faces:
        if type(face.Surface).__name__!='Cylinder' or face.Orientation!='Reversed':continue
        if abs(abs(face.Surface.Axis.dot(direction))-1)>1e-7 or abs(2*face.Surface.Radius-diameter)>1e-5:continue
        lo,hi=interval(face,direction)
        if abs(face.Area-math.pi*diameter*(hi-lo))<1e-6:bores.append((face,lo,hi))
    if len(bores)!=1:return finding(False,'Unique full nominal insert bore is not measured',insert=identity)
    face,lo,hi=bores[0]
    if abs(hi-lo-dims['length'])>.05:return finding(False,'Actual insert extent differs from sourced installed length',True,insert=identity,cad_mm=hi-lo,catalog_mm=dims['length'])
    tips=op.get('tool_tip_path',[]);withdrawal=op.get('tool_withdrawal_tip_path',[])
    working=working_path(tips,op.get('translation_path',[]))
    if working is None:return finding(False,'Insert driver working stroke missing',insert=identity)
    valid=validate_paths(tips,withdrawal,axis,working)
    if valid['status']!='PASS':return dict(valid,insert=identity)
    tip=A.Vector(*working[-1]);center=face.Surface.Center
    if (tip-center).cross(direction).Length>1e-6 or abs(tip.dot(direction)-lo)>1e-6 or spec['tip_length_mm']<hi-lo:
        return finding(False,'Mandrel must align with and reach the far end of the measured insert bore',insert=identity)
    # The mandrel follows the insert. Check target-relative entry/withdrawal;
    # foreign bodies are independently checked over this same working stroke.
    delta=A.Vector(*working[0])-tip
    for path,base,top in [(tips,tip+delta,hi+delta.dot(direction)),(withdrawal,tip,hi)]:
        if any((A.Vector(*p)-base).cross(direction).Length>1e-6 or (A.Vector(*p)-base).dot(direction)<-1e-6 for p in path):
            return finding(False,'Insert mandrel entry and withdrawal must stay on the measured open bore axis',insert=identity)
        exterior=path[0] if path is tips else path[-1]
        if A.Vector(*exterior).dot(direction)<top:
            return finding(False,'Insert mandrel path must reach beyond the bore opening',insert=identity)
    from assembly import tool_shape
    overlap=tool_shape(list(tip),axis,spec).common(shape).Volume
    if overlap>1e-6:return finding(False,'Mandrel or tool body intersects the actual insert',True,insert=identity,overlap_mm3=overlap)
    return finding(True,'Nominal sourced insert bore and threaded mandrel engagement measured',insert=identity,
                   engagement_mm=hi-lo,mandrel_diameter_mm=diameter,ideal_thread_installation=True,working_tip_path=working)

def run(source,run):
    rule=read(ROOT/'rules/nominal_assembly_v2_draft.json');man=read(source/'design_manifest.json');plan=read(source/'assembly_plan.json')
    parts={}
    for file in (run/'cad/parts').glob('*.brep'):
        shape=Part.Shape();shape.read(str(file));parts[file.stem]=shape
    metadata={r['instance_id']:r for r in man['instances']};fits=read(run/'fit_result.json')
    procurement=read(run/'procurement_result.json');doc=read(source/'structural_interfaces.json')
    sequence=trace(plan,parts,required_connections(man,doc));steps={r['operation']:r for r in sequence['steps']}
    write(run/'assembly_sequence.json',sequence)
    # Missing occurrence/pose/joint intent is an independently established A1
    # failure under the frozen contract. Geometric paths cannot supply that
    # missing intent. Return the precise ledger and explicit deferred coverage;
    # never label an unvisited physical check a collision or a pass.
    if sequence['status']!='PASS':
        tests={'A1':{k:v for k,v in sequence.items() if k!='steps'}}
        for key in ['A2','A3','A4','A5']:
            tests[key]=dict(**finding(False,'Not run: complete assembly occurrence, pose and joint-completion evidence is required first'),
                            evaluation_state='NOT_RUN',dependency='A1')
        tests['A5']['physical_holding_capacity_certified']=False
        result=conjunction(list(tests.values()),'Assembly plan is incomplete; see A1 missing occurrences, poses and connection completion records')
        result.update(checks=tests,operations=[],tool_checks=[],method=rule['version'],
                      model_assumptions=rule,rule_sha256=sha(ROOT/'rules/nominal_assembly_v2_draft.json'),
                      short_circuit=dict(decisive_operation=None,decisive_check='A1',
                          remaining_motion_operations_not_run=[op['id'] for op in plan['operations']],
                          reason='Missing submitted sequence intent; dependent geometry cannot establish it'),
                      diagnostic_coverage=0,physical_assembly_certified=False)
        write(run/'assembly_result.json',result)
        print('Nominal assembly',result['status'])
        return
    from assembly_execution import checkpoint
    checkpoint(run,sequence,phase='fixture geometry')
    from fixture_inputs import restore
    from fixture_sequence import audit as fixtures_audit
    fixtures,inventory=restore(run/'cad')
    lifecycle=fixtures_audit(plan,parts,fixtures,sequence) if inventory['status']=='PASS' else inventory
    fixture_steps={r['operation']:r for r in lifecycle.get('lifecycle',{}).get('steps',[])}
    from fastener_seating import operations as seat_operations
    from thread_installation import operations as thread_operations
    from press_installation import operations as press_operations
    checkpoint(run,sequence,phase='seating and installation geometry',lifecycle=lifecycle)
    seats=seat_operations(plan,sequence,parts,metadata,doc['connections'],procurement)
    threads=thread_operations(plan,sequence,dict(parts,**fixtures),seats,fixture_steps=fixture_steps)
    presses=press_operations(plan,sequence,parts,metadata,fits)
    tools=read(ROOT/'rules/tools.json');motions=[];toolrows=[]
    from tool_access import clearance
    from screw_tool import operation as screw_engagement,working_path
    decisive_operation=None;decisive_check=None
    for op_index,op in enumerate(plan['operations']):
        oid=op['id'];step=steps[oid];action=op['action'];ids=op.get('instances',[])
        if action in ['fixture_install','fixture_remove']:continue
        fixture=fixture_steps.get(oid,{});before=dict(step['before'],**fixture.get('before',{}))
        after=dict(step['after'],**fixture.get('after',{}));shapes=dict(parts,**fixtures)
        conditional=[r for r in presses['operations'] if r.get('operation')==oid]
        checkpoint(run,sequence,motions,toolrows,lifecycle,phase='part path',operation=oid)
        pairs=check_motion(shapes,ids,before,op.get('translation_path',[]),step.get('path_valid') is True,conditional)
        # Tangent nominal screw threads/seats can exhaust generic distance
        # subdivision. Reuse the measured all-phase swept envelope for the SAME
        # operation/obstacle; a declaration or unrelated seat cannot waive A2.
        thread=next((r for r in threads['operations'] if r.get('operation')==oid and r.get('status')=='PASS'),None)
        if thread:
            certified={r['obstacle']:r for r in thread.get('checks',[]) if r.get('status')=='PASS'}
            pairs=[dict(certified[r['obstacle']],generic_path_diagnostic=r,method='measured-nominal-thread-sweep')
                   if r.get('finding_code')=='missing_evidence' and r.get('obstacle') in certified else r for r in pairs]
        motions.append(dict(operation=oid,**conjunction(pairs,'Measured continuous occurrence path')))
        if motions[-1]['finding_code']=='demonstrated_failure':
            # AS is a conjunction. A measured counterexample decides its zero;
            # don't spend the stage budget collecting redundant path failures.
            # Unvisited checks remain explicit coverage limits, never PASS.
            decisive_operation=oid;decisive_check='A2'
            break
        if action not in ['fasten','insert_install']:continue
        if step.get('path_valid') is not True or any(after.get(i) is None for i in ids):
            toolrows.append(dict(operation=oid,**finding(False,'Known continuous target pose required')));continue
        spec=tools['tools'].get(op.get('tool_id')) if action=='fasten' else dict(tools['insert_tool'])
        if spec is None:toolrows.append(dict(operation=oid,**finding(False,'Known tool envelope required')));continue
        if action=='insert_install' and len(ids)==1 and metadata[ids[0]].get('nominal_thread') in ['M2','M3']:
            spec['tip_radius_mm']=float(metadata[ids[0]]['nominal_thread'][1:])/2
        entry=op.get('tool_tip_path',[]);withdraw=op.get('tool_withdrawal_tip_path',[]);axis=op.get('tool_axis')
        work=working_path(entry,op.get('translation_path',[]))
        checkpoint(run,sequence,motions,toolrows,lifecycle,phase='tool path and engagement',operation=oid)
        travel=clearance(shapes,after,ids,entry,withdraw,axis,spec,work)
        engagement=(screw_engagement(shifted(parts[ids[0]],after[ids[0]]),ids[0],entry,withdraw,axis,spec,procurement,op['translation_path'])
                    if action=='fasten' and len(ids)==1 else insert_engagement(op,step,parts,metadata,procurement,spec))
        toolrows.append(dict(operation=oid,**conjunction([travel,engagement],'Measured internal installation-tool access')))
        if toolrows[-1]['finding_code']=='demonstrated_failure':
            decisive_operation=oid;decisive_check='A3'
            break
    required={i for i,r in metadata.items() if {'INSERT','FASTENER'} & set(r.get('roles',[]))}
    covered={i for op in plan['operations'] if op['action'] in ['fasten','insert_install'] for i in op.get('instances',[])}
    if required-covered:toolrows.append(finding(False,'Hardware lacks an installation tool operation',missing=sorted(required-covered)))
    # Fit thresholds, final seating and the existing nominal press strain model
    # remain measured. Ideal tooling discharges only holding/actuator capacity.
    kin=read(run/'kinematics.json') if (run/'kinematics.json').exists() else {}
    not_run=[]
    if decisive_operation is not None:
        not_run=[op['id'] for op in plan['operations'][op_index+1:]
                 if op['action'] not in ['fixture_install','fixture_remove']]
        deferred=dict(**finding(False,'Not run after an independently measured assembly counterexample'),
                      evaluation_state='NOT_RUN',decisive_operation=decisive_operation)
        if decisive_check=='A3' and not_run:
            motions.append(dict(deferred))
        toolrows.append(dict(deferred))
        mating=[dict(deferred)]
    else:
        checkpoint(run,sequence,motions,toolrows,lifecycle,phase='final mating seats')
        mating=mating_seats(doc['connections'],parts,fits,kin,metadata)
    installation=[fits,*mating,*seats['operations'],*threads['operations'],*presses['operations']]
    for row in fits.get('interfaces',[]):
        measured=row.get('measured',{})
        if measured.get('diametral_clearance_mm',0)<-1e-5 and not any(p.get('interface_id')==row.get('interface_id') for p in presses['operations']):
            installation.append(finding(False,'Interference fit lacks measured installation coverage',interface_id=row.get('interface_id')))
    from assembly_coverage import describe as motion_coverage
    tests={'A1':{k:v for k,v in sequence.items() if k!='steps'},
           'A2':motion_coverage(conjunction(motions,'Measured submitted occurrence paths'),motions,not_run,decisive_operation is not None),
           'A3':conjunction(toolrows,'Internal tool access and engagement measured'),
           'A4':conjunction(installation,'Nominal fit, seating and installation geometry measured'),
           'A5':dict(lifecycle,ideal_holding_assumption=rule['version'],physical_holding_capacity_certified=False)}
    result=conjunction(list(tests.values()),'Nominal assembly checks complete' if all(r['status']=='PASS' for r in tests.values()) else 'Nominal assembly check failed or lacks evidence')
    result.update(checks=tests,operations=motions,tool_checks=toolrows,method=rule['version'],
                  model_assumptions=rule,rule_sha256=sha(ROOT/'rules/nominal_assembly_v2_draft.json'),
                  short_circuit=dict(decisive_operation=decisive_operation,decisive_check=decisive_check,remaining_motion_operations_not_run=not_run,
                      reason='AS conjunction decided by measured counterexample' if decisive_operation else None),
                  diagnostic_coverage=20*sum(r['status']=='PASS' for r in tests.values()),physical_assembly_certified=False)
    write(run/'assembly_result.json',result)
    print('Nominal assembly',result['status'])

if __name__=='__main__':run(*map(Path,sys.argv[1:3]))
