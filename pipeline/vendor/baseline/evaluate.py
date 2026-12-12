"""Program-first, independently reproducible gearbox reevaluation entry point."""
import argparse,csv,json,math,sys,time,shutil
from pathlib import Path
from common import ROOT,SETTINGS,WEIGHTS,DENSITIES,read,write,sha,command,finding
from numerics import kinematics,support,nominal_inertia,fits,same_nominal_owner
import fem_adapter,manufacturing,procurement

def geometry_scores(measured):
    result={}
    for identity,key,upper,span in [('SO-MASS','mass_g',281,150),('SO-DIAMETER','diameter_mm',70,14),('SO-HEIGHT','height_mm',50,19.3)]:
        value=measured.get(key)
        valid=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
        result[identity]=dict(**finding(valid,'Frozen formula on fresh CAD measurement' if valid else 'Finite measured '+key+' is unavailable'),
                             score_contribution=WEIGHTS[identity]*max(0,min(1,(upper-value)/span)) if valid else 0)
    return result

def basic(source,run,man,inventory,kin,rs,rotation=None):
    parts={p['instance_id']:p for p in inventory['parts']};meta={r['instance_id']:r for r in man['instances']};mass=131+sum(p['volume_mm3']*DENSITIES[meta[id]['material']]for id,p in parts.items()if meta[id]['material']!='supplied_motor');D=2*max(28,max(p['envelope']['radius_upper_mm']for p in parts.values()));Dl=2*max(28,max(p['envelope']['radius_lower_mm']for p in parts.values()));H=max(30.7,max(p['bbox_mm'][1][2]for p in parts.values()))-min(0,min(p['bbox_mm'][0][2]for p in parts.values()))
    measured=dict(mass_g=mass,diameter_mm=D,diameter_lower_mm=Dl,height_mm=H);c={}
    from envelope_check import assess as assess_envelope
    c['HC-03']=assess_envelope(inventory,man)
    write(run/'cad/envelope_result.json',c['HC-03'])
    measured['diameter_measurement_kind']='conservative_upper_bound_not_used_for_HC03'
    c['HC-02']=finding(kin['valid']and abs(kin['ratio_float']-16)<1e-10,'Independent section tooth counts, pitch/axis closure and rational Willis ratio',kin['valid']and abs(kin['ratio_float']-16)>=1e-10)
    from interfaces import output_insert_seats, qualified_output_faces
    outid=man['output_instance_id'];out=parts[outid];seats=[]
    for seat in output_insert_seats(man,inventory):
        matching=qualified_output_faces(seat)
        seats.append({'insert':seat['insert'],'output_faces':matching})
    outputok=len(seats)==4 and all(x['output_faces']for x in seats)and same_nominal_owner(man['stages'][-1]['carrier'],outid,rotation)
    c['FR-03']=finding(outputok,'Actual last carrier/output identity and four measured insert seats',seats=seats)
    c['HC-04']=finding(outputok,'Exactly four nominal M2 insert bodies with measured output engagement and matching seats',seats=seats)
    threaded=[r for r in man['instances']if 'FASTENER'in r.get('roles',[])or 'INSERT'in r.get('roles',[])];checks=[]
    for r in threaded:
        typ=r.get('fastener_type');p=parts[r['instance_id']];good=r.get('nominal_thread')in ['M2','M3']and typ in ['countersunk_screw','helical_insert'];faces=p['faces']
        nominal=float(r.get('nominal_thread','M0')[1:])/2
        if typ=='countersunk_screw':good &=any(f['type']=='Cone'for f in faces)and any(f['type']=='Cylinder'and f['orientation']=='Forward'and abs(f['Radius']-nominal)<.01 for f in faces)
        if typ=='helical_insert':good &=any(f['type']=='Cylinder'and f['orientation']=='Reversed'and abs(f['Radius']-nominal)<.01 for f in faces)
        checks.append(dict(instance_id=r['instance_id'],pass_geometry=bool(good)))
    c['HC-06']=finding(bool(checks)and all(x['pass_geometry']for x in checks),'Permitted nominal threads/types and countersunk CAD head geometry; product correspondence audited separately',checks=checks)
    # Fixed reaction connectivity from geometrically checked declared interfaces.
    edges=read(run/'cad/edges.json');graph={id:set()for id in parts}
    for e in edges:
        if e.get('type')in ['BOLTED','FORM_LOCKED','PRESS_FIT','RIGID','FIXED']and e.get('distance_mm')is not None and e['distance_mm']<.15:graph[e['a']].add(e['b']);graph[e['b']].add(e['a'])
    anchors=[]
    for ref in man.get('fixture_face_ids',[]):
        try:
            id,idx=ref.rsplit(':Face',1);f=parts[id]['faces'][int(idx)-1]
            if f['area_mm2']>1 and f['type']=='Plane':anchors.append(id)
        except (KeyError,ValueError,IndexError):pass
    reachable=set(anchors);todo=list(anchors)
    while todo:
        for id in graph[todo.pop()]-reachable:reachable.add(id);todo.append(id)
    from stationary_certificates import mountability
    rings={s['ring']for s in man['stages']}
    contacts=read(run/'cad/joint_contacts.json')if (run/'cad/joint_contacts.json').exists()else{}
    c['FR-04']=mountability(anchors,rings,reachable,edges,contacts.get('connections',[]))
    c['FR-02']=finding(kin['valid']and rs['status']=='PASS'and c['FR-04']['status']=='PASS','Two sequential gear stages plus support and stationary reaction paths',rs['finding_code']=='demonstrated_failure')
    return measured,c

def report(run,criteria,measurements,timings,provenance,allow_feedback_agent=False):
    for id in WEIGHTS:
        if id not in criteria:criteria[id]=finding(False,'Independent check did not produce a certificate')
    for id,row in criteria.items():
        if not id.startswith('SO-'):row['score_contribution']=WEIGHTS[id]if row['status']=='PASS'else 0.
        row['id']=id
    score=sum(r['score_contribution']for r in criteria.values());feasible=all(r['status']=='PASS'for r in criteria.values());result={'pipeline_version':'hybrid-v1.3.28','scoring_version':'weights-20261117-mass4-diameter4-height4','score':score,'scoped_feasible':feasible,'criteria':list(criteria.values()),'measurements':measurements,'timings':timings,'provenance':provenance,'limitations':['Nominal geometry and frozen linear model only; no physical friction, durability or calibrated breaking torque','This is a development evaluation. See the release validation record; results do not establish generalization to arbitrary mechanisms.','Nominal inertia ownership is scored separately from physical retention','Conservative unresolved certificates score zero with explicit reason; they are not demonstrated physical failures']}
    result['certification_gaps']=[id for id,r in criteria.items()if r['finding_code']=='missing_evidence'];result['decision_complete']=True;result['full_diagnostic_coverage']=False
    write(run/'eval_result.json',result)
    text=f'# Programmatic reevaluation\n\nScore **{score:.6f}/100**; scoped feasible **{feasible}**.\n\n'
    text+='| Criterion | Status | Points | Evidence / reason |\n|---|---|---:|---|\n'
    for id,r in criteria.items():text+=f'| {id} | {r["status"]} | {r["score_contribution"]:.6f} | {r["reason"].replace("|","/")} |\n'
    text+='\nMeasurements: '+json.dumps(measurements)+'\n\nTimings (seconds): '+json.dumps(timings)+'\n\n'
    text+='\n'.join('- '+x for x in result['limitations'])+'\n\nSee the JSON result and per-check evidence files for measured witnesses, omitted certificates and solver validity.\n'
    from diagnostics import details
    text+=details(run)
    from manufacturing_feedback import feedback_text
    support_details=feedback_text(run)
    text+=support_details
    from feedback import render
    feedback=render(result,run)
    (run/'evaluation_report.md').write_text(text+'\nActionable criterion findings:\n\n'+feedback)
    if allow_feedback_agent:
        from feedback_agent import generate
        feedback=generate(run,feedback,preserve_all=True)
    feedback+=support_details  # Never let editorial selection hide part/image coverage.
    feedback+='\n\nSubmission format for the next iteration:\n'+(ROOT/'SUBMISSION_FORMAT.txt').read_text()
    (run/'feedback.txt').write_text(feedback);return result

def evaluate(source,run,catalog,fem_interpretation=None,allow_interpretation=False):
    source=source.resolve();run=run.resolve()
    if run.exists():raise ValueError('Use a new output directory to preserve all prior evidence')
    run.mkdir(parents=True);started=time.monotonic();timings={}
    original_source=source
    from submission_contract import check as check_submission
    input_contract=check_submission(source)
    from canonical_format import bearing_owner_errors
    input_contract['errors'].extend(bearing_owner_errors(read(source/'rotational_support.json')))
    input_contract['format_valid']=not input_contract['errors']
    write(run/'submission_format_validation.json',input_contract)
    if not input_contract['format_valid']:
        from invalid_submission import report as invalid_report
        return invalid_report(source,run,input_contract,'hybrid-v1.3.28')
    from normalize import prepare
    source=prepare(source,run/'input_interpretation',allow_interpretation)
    source_files=['assembly.FCStd','assembly.step','bom.csv','purchase_bom.csv','design_manifest.json','rotational_support.json','fit_table.json','assembly_plan.json','inertia_map.json'];source_files += [f for f in ['structural_interfaces.json','assembly_fixtures.json','assembly_fixtures.step'] if (source/f).exists()];provenance={'input_hashes':{f:sha(source/f)for f in source_files},'code_hashes':{str(f.relative_to(ROOT)):sha(f)for folder in [ROOT,ROOT/'helpers',ROOT/'rules']for f in folder.glob('*')if f.is_file()},'source':str(source),'original_source':str(original_source),'interpretation_record':str(run/'input_interpretation/normalization.json'),'prior_evaluation_results_used':False,'development_designs':'See release validation record; this is an evolving development evaluator'}
    write(run/'provenance.json',provenance)
    def stage(name,fn):
        write(run/'status.json',{'status':'RUNNING','stage':name,'elapsed_seconds':time.monotonic()-started});t=time.monotonic();value=fn();timings[name]=time.monotonic()-t;write(run/'timings.json',timings);return value
    stage('cad',lambda:command([ROOT/'cad.py',source,run/'cad'],run/'cad.log',timeout=1200,cad=True))
    man=read(source/'design_manifest.json');rot=read(source/'rotational_support.json');inventory=read(run/'cad/inventory.json');parts={p['instance_id']:p for p in inventory['parts']}
    kin=stage('kinematics',lambda:kinematics(man,read(run/'cad/gears.json'),parts,rot));write(run/'kinematics.json',kin)
    rs=stage('bearing_support',lambda:support(rot,read(run/'cad/bearings.json'),man));write(run/'rotational_support_result.json',rs)
    fit=stage('fits',lambda:fits(read(run/'cad/fits.json'),man));write(run/'fit_result.json',fit)
    from press_fit_attachments import audit as audit_press_attachments
    attachments=audit_press_attachments(fit)
    write(run/'press_fit_attachments.json',attachments)
    from rigid_connectivity import audit as audit_rigid_connectivity, proxy_exemptions
    rigid=audit_rigid_connectivity(rot.get('rigid_groups',{}),read(run/'cad/joint_contacts.json'),attachments,read(run/'cad/retention_contacts.json'),proxy_exemptions(read(run/'cad/bearing_envelopes.json'),man))
    write(run/'rigid_connectivity.json',rigid)
    from bearing_attachments import evaluate as verify_ring_attachments
    ring_attachments=verify_ring_attachments(read(source/'structural_interfaces.json'),rot,rigid,attachments,read(run/'cad/joint_contacts.json'))
    write(run/'bearing_attachment_result.json',ring_attachments)
    measured,criteria=basic(source,run,man,inventory,kin,rs,rot);criteria['RS-01']=rs;criteria['FIT-01']=fit
    mapping,iner=stage('inertia',lambda:nominal_inertia(man,rot,kin,inventory));write(run/'inertia_map.json',mapping);write(run/'inertia_result.json',iner);measured['J_output_kg_m2']=iner.get('J_output_kg_m2')
    if iner['status']=='PASS':
        stage('running_clearance',lambda:command([ROOT/'clearance.py',source,run],run/'clearance.log',timeout=600,cad=True))
        clearance=read(run/'clearance_result.json')
    else:
        clearance=finding(False,'Running-clearance certificate unavailable without a complete verified motion map')
        write(run/'clearance_result.json',clearance)
    rs['running_clearance']=clearance
    if clearance['status']=='FAIL':rs['status']='FAIL'
    write(run/'rotational_support_result.json',rs)
    criteria['SO-INERTIA']=dict(**finding(iner['status']=='PASS','Independently derived nominal motion rates and complete CAD energy sum'),score_contribution=iner.get('score_contribution',0))
    criteria.update(geometry_scores(measured))
    import static_fem
    torque=stage('fem',lambda:static_fem.evaluate(source,run,man,inventory,kin));write(run/'torque_result.json',torque)
    criteria['HC-05']=torque
    from catalog_completion import complete as complete_catalog
    catalog=stage('catalog_request_completion',lambda:complete_catalog(source,run,catalog.resolve(),allow_interpretation))
    cat=stage('procurement',lambda:procurement.evaluate(source,run,man,rot,inventory,catalog.resolve()));write(run/'procurement_result.json',cat);criteria['SRC-01']=cat
    from installed_threads import bounded_execute as execute_installed_threads
    stage('installed_thread_attachments',lambda:execute_installed_threads(source,run))
    rigid=audit_rigid_connectivity(rot.get('rigid_groups',{}),read(run/'cad/joint_contacts.json'),attachments,
                                  read(run/'cad/retention_contacts.json'),proxy_exemptions(read(run/'cad/bearing_envelopes.json'),man),
                                  read(run/'installed_thread_attachments.json'))
    write(run/'rigid_connectivity.json',rigid)
    # FR-04 must use final independently measured attachment proofs, after sourcing.
    from stationary_certificates import mountability
    previous=criteria['FR-04']
    criteria['FR-04']=mountability(previous['anchors'],{s['ring'] for s in man['stages']},
        previous.get('reachable',previous.get('certified_reachable',[])),read(run/'cad/edges.json'),
        read(run/'cad/joint_contacts.json').get('connections',[]),rigid)
    criteria['FR-04']['evidence_files']=['rigid_connectivity.json','installed_thread_attachments.json','cad/joint_contacts.json']
    ring_attachments=verify_ring_attachments(read(source/'structural_interfaces.json'),rot,rigid,attachments,read(run/'cad/joint_contacts.json'))
    write(run/'bearing_attachment_result.json',ring_attachments)
    from assembly_execution import execute as execute_assembly
    stage('assembly',lambda:execute_assembly(source,run));criteria['AS-01']=read(run/'assembly_result.json')
    criteria['MF-01']=stage('manufacturing',lambda:manufacturing.evaluate(run,man))
    import support_certificates
    r2=support_certificates.interfaces(rs,read(run/'cad/bearing_envelopes.json'),attachments,cat,rot,rigid)
    r2['attachment_records']=ring_attachments
    if ring_attachments['status']!='PASS':
        if r2['status']=='PASS':r2.update(status='FAIL',finding_code='missing_evidence')
        r2['missing_evidence']=ring_attachments.get('missing_evidence',[])
    from verified_support import evaluate as verify_support_network
    verified=verify_support_network(rot,man,inventory,rs,r2,rigid,read(run/'cad/bearing_envelopes.json'))
    write(run/'verified_support_network.json',verified)
    write(run/'legacy_support_diagnostic.json',rs)
    from axial_stacks import evaluate as verify_axial_stacks
    axial=verify_axial_stacks(rot,rs,r2,verified,fit,clearance)
    write(run/'axial_stack_result.json',axial)
    rs['checks']={'R1':support_certificates.coverage(rot,man,rs,rigid,verified),
                  'R2':r2,
                  'R3':verified,
                  'R4':axial,
                  'R5':finding(clearance['status']=='PASS','All-phase separation certificates or actual-pose witnesses',clearance['finding_code']=='demonstrated_failure'),
                  'R6':finding(criteria['AS-01']['status']=='PASS'and fit['status']=='PASS','Installation and fit certificates reused',criteria['AS-01']['finding_code']=='demonstrated_failure')}
    rs['status']='PASS' if all(x['status']=='PASS' for x in rs['checks'].values()) else 'FAIL'
    rs['finding_code']=('verified_pass' if rs['status']=='PASS' else 'demonstrated_failure'
                        if any(x['finding_code']=='demonstrated_failure' for x in rs['checks'].values()) else 'missing_evidence')
    rs['reason']='Measured bearing interfaces, verified rigid ownership and six-DOF support; fit, clearance and installation checked separately'
    rs['method']='nominal-bearing-support-v1'
    rs['legacy_five_dof_diagnostic_only']=True
    rs['global_constraints']=verified.get('network',{})
    rs['joints']=verified.get('network',{}).get('joint_results',[])
    rs['joint_specs']=verified.get('joint_specs',[])
    rs['occurrence_coverage']=rigid
    rs['evidence_files']=['verified_support_network.json','axial_stack_result.json','rigid_connectivity.json','bearing_attachment_result.json','cad/bearing_envelopes.json',
                          'cad/retention_contacts.json','press_fit_attachments.json','procurement_result.json']
    write(run/'legacy_combined_support_v1.json',rs)
    # v28: nominal support is a separate engineering criterion. Retain old
    # combined diagnostics, but installation/fit capacity/full-cycle clearance
    # no longer veto RS-01. Other gates keep their own results and weights.
    from bearing_support_stage import execute as nominal_bearing_support
    rs=stage('nominal_bearing_support',lambda:nominal_bearing_support(source,run))
    write(run/'rotational_support_result.json',rs);criteria['RS-01']=rs
    criteria['FR-02']=finding(kin['valid'] and rs['status']=='PASS' and criteria['FR-04']['status']=='PASS',
                            'Two sequential stages require verified bearing support and stationary reaction paths; nominal ratio is measured separately',rs['finding_code']=='demonstrated_failure')
    if any(sha(source/f)!=h for f,h in provenance['input_hashes'].items()):raise ValueError('Source mutation detected')
    timings['total']=time.monotonic()-started;result=report(run,criteria,measured,timings,provenance,allow_feedback_agent=allow_interpretation);write(run/'status.json',{'status':'COMPLETE','score':result['score'],'scoped_feasible':result['scoped_feasible'],'elapsed_seconds':time.monotonic()-started});return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);p.add_argument('--catalog',type=Path,default=ROOT/'catalog_interpretation');p.add_argument('--fem-interpretation',type=Path);p.add_argument('--allow-interpretation',action='store_true');a=p.parse_args()
    try:r=evaluate(a.source,a.output,a.catalog,a.fem_interpretation,a.allow_interpretation);print(json.dumps({k:r[k]for k in ['score','scoped_feasible','measurements','timings']}))
    except Exception as e:
        write(a.output/'status.json',{'status':'ERROR','error':str(e)});raise
