"""Construct output-carrier screen from actual coaxial seats and derived forces.
No face numbers, tooth counts, pin radius, or iteration-specific dimensions fixed.
"""
import math
from common import read,write,sha,finding,command,ROOT

def cylinders(part):return [f for f in part['faces']if f['type']=='Cylinder'and abs(f['Axis'][2])>.999999]
def selector(c,zrange):
    return {'cylinder':{'origin':[c['Center'][0],c['Center'][1],0],'axis':[0,0,1],'radius_mm':c['Radius'],'tolerance_mm':.08,'axial_range_mm':zrange}}
def pin_contact(carrier,pin,man,inventory,declared=None):
    parts={p['instance_id']:p for p in inventory['parts']};meta={x['instance_id']:x for x in man['instances']}
    xy=pin['axis_xy_mm'];seats=[c for c in cylinders(parts[carrier])if c['orientation']=='Reversed'and math.dist(c['Center'][:2],xy)<.03];candidates=[]
    if declared is not None:
        matches=[c for c in declared if math.dist(c['face']['Center'][:2],xy)<1e-4 and c['range_mm'][1]-c['range_mm'][0]>.16]
        if len(matches)!=1:raise ValueError('Pin seat requires one measured declared mating-face pair for '+pin['planet'])
        contact=matches[0]
        return dict(contact,face=contact['face']['face'],selector=selector(contact['face'],contact['range_mm']))
    for id,p in parts.items():
        if meta[id]['material']=='PLA' or id==carrier:continue
        for pc in cylinders(p):
            if pc['orientation']!='Forward' or math.dist(pc['Center'][:2],xy)>.03:continue
            for c in seats:
                lo=max(c['bbox_mm'][0][2],pc['bbox_mm'][0][2]);hi=min(c['bbox_mm'][1][2],pc['bbox_mm'][1][2])
                if hi-lo>.16 and abs(c['Radius']-pc['Radius'])<.08:candidates.append((abs(c['Radius']-pc['Radius']),id,c,lo,hi))
    if not candidates:raise ValueError('No actual pin load-transfer seat '+pin['planet'])
    _,id,c,lo,hi=min(candidates,key=lambda x:(x[0],-(x[4]-x[3]),x[1]))
    return {'selector':selector(c,[lo,hi]),'face':c['face'],'hardware':id,'range_mm':[lo,hi]}
def prepare(source,run,man,inventory,kin):
    parts={p['instance_id']:p for p in inventory['parts']};outid=man['output_instance_id'];out=parts[outid];meta={x['instance_id']:x for x in man['instances']};cs=cylinders(out);fixed=[];loads=[];mapping=[]
    if not kin['valid']:raise ValueError('No verified planetary kinematic/load map')
    from contact_metadata import load as load_contacts,contacts
    declared_rows=load_contacts(source,inventory)
    declared=contacts(declared_rows,outid,parts,{i:r['material'] for i,r in meta.items()}) if declared_rows is not None else None
    if declared is not None:
        write(run/'measured_contact_metadata.json',{'input_step_sha256':sha(source/'assembly.step'),
            'contacts':[{k:v for k,v in c.items() if k!='face'}|{'receiver_face':c['face']['face']} for c in declared],
            'method':'Declared mating face identities; actual complete-cylinder overlap; whole-facet containment in solver'})
    stage=next(s for s in kin['loads']if s['carrier']==outid)
    from interfaces import output_insert_seats
    for seat in output_insert_seats(man,inventory):
        if len(seat['matches'])!=1:raise ValueError('Ambiguous output insert seat '+seat['insert'])
        match=seat['matches'][0];c=match['face'];lo,hi=match['range_mm']
        if declared is not None:
            bound=[r for r in declared if r['hardware']==seat['insert'] and r['face']['face']==c['face']]
            if len(bound)!=1:raise ValueError('Output clamp requires one measured declared mating-face pair for '+seat['insert'])
            lo,hi=bound[0]['range_mm']
        if hi-lo<.16:raise ValueError('No finite insert engagement')
        fixed.append(selector(c,[lo,hi]));mapping.append({'role':'clamp_actual_output_insert','part':seat['insert'],'output_face':c['face'],'range_mm':[lo,hi]})
    if len(fixed)!=4:raise ValueError('Four actual insert interfaces required for this adapter')
    for pin in stage['pins']:
        contact=pin_contact(outid,pin,man,inventory,declared);xy=pin['axis_xy_mm']
        loads.append({'selector':contact['selector'],'force_N':pin['pin_force_N'],'moment_Nmm':[0,0,0],'moment_center_mm':[*xy,pin['gear_plane_z_mm']]})
        mapping.append({'role':'rigid_pin_transfers_gear_force','pin':contact['hardware'],'planet':pin['planet'],'output_face':contact['face'],'range_mm':contact['range_mm'],'force_plane_z_mm':pin['gear_plane_z_mm']})
    spec={'step':str(run/'cad/parts'/f'{outid}.step'),'fixed_patches':fixed,'loads':loads}
    required=[p['instance_id']for p in inventory['parts']if meta[p['instance_id']]['material']=='PLA']
    setup={'method':'fixed-resolution-linear-part-FEM-v1','input_step_sha256':sha(source/'assembly.step'),'output_equivalent_torque_Nmm':1910,'load_table':kin['loads'],'interface_mapping':mapping,'coverage':[{'part':id,'status':'selected_first'if id==outid else'pending_if_first_passes'}for id in required],'assumptions':['Fixed original prescribed linear component surrogate and material/mesh caps','Output insert seats clamp actual nominal interfaces; this does not establish bearing support or supplier correspondence','Pin force uses measured tooth-face axial center and actual pin seat; reverse SAME loads for negative sign','First valid allowable failure ends torque computation; remaining criteria continue'],'spec':spec}
    setup['external_load_case']={'model':'input-driven locked-output nominal static component surrogate',
        'base_supported':True,'output_locked':True,'verified_ratio':kin['ratio_float'],
        'input_torque_Nmm':1910/kin['ratio_float'],'output_equivalent_torque_Nmm':1910,
        'signed_directions':[-1,1],'pose_count':1,'dynamic_simulation':False}
    write(run/'analysis_setup.json',setup);write(run/'fem/spec.json',spec);write(run/'fem/setup_hash.json',{'sha256':sha(run/'analysis_setup.json')})
    return setup
def evaluate(source,run,man,inventory,kin):
    try:setup=prepare(source,run,man,inventory,kin)
    except (ValueError,KeyError)as e:return finding(False,str(e),model_strength_verdict=None,method='fixed-resolution-linear-part-FEM-v1')
    try:command([ROOT/'helpers/fast_fem.py',run/'fem/spec.json',run/'fem/component'],run/'fem/driver.log',timeout=165,extra_env={'FEM_BUDGET_LEDGER':str(run/'fem/budget.json')})
    except Exception as e:
        if not (run/'fem/component/result.json').exists():return finding(False,str(e),model_strength_verdict=None)
    result=read(run/'fem/component/result.json')
    if not result.get('analysis_valid'):return finding(False,'Numerical certificate invalid; no strength verdict',solver=result,model_strength_verdict=None)
    if result['status']=='FAIL':return finding(False,'Valid component allowable exceedance; other component solves omitted under first-failure rule.',True,method='fixed-resolution-linear-part-FEM-v1',model_strength_verdict='FAIL',solver=result,coverage=setup['coverage'],load_path_coverage_complete=False)
    return finding(False,'Output carrier passes; additional component load adapters required before whole torque PASS. This is a benchmark rejection, not demonstrated weakness.',method='fixed-resolution-linear-part-FEM-v1',model_strength_verdict=None,solver=result,coverage=setup['coverage'],needs_agent_interpretation=True)
