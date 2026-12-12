"""Strict declaration checks before CAD. Geometry never follows an English name.

Existing artifact filenames stay stable; typed fields are authoritative and
redundant legacy roles are checked exactly, not interpreted as synonyms.
"""
import math
from typed_registry import VERSION, BODY_CLASSES, MANUFACTURING, FEATURES, PROCESSES, BALL_TYPES, LAWS, roles

def validate(docs, hashes):
    errors=[]
    def err(path, reason): errors.append(dict(path=path,reason=reason))
    contract=docs.get('submission_contract.json',{})
    if contract.get('version')!=VERSION:err('submission_contract.json/version','Exact supported typed contract required: '+VERSION)
    if contract.get('assembly_step_sha256')!=hashes.get('assembly.step'):err('submission_contract.json/assembly_step_sha256','Exact STEP binding required')
    if set(contract)-{'version','assembly_step_sha256','features','assembly_path_model','holding_model'}:err('submission_contract.json','Unknown contract field')
    if contract.get('assembly_path_model')!='piecewise_linear_translation_world_mm':err('submission_contract.json/assembly_path_model','Supported paths are complete world-frame translations at fixed CAD orientation')
    if contract.get('holding_model')!='ideal_external_assembly_holding_only':err('submission_contract.json/holding_model','Explicit published assembly-only holding convention required; never a FEM support')
    def index(rows,key,path):
        out={}
        if not isinstance(rows,list):err(path,'Array required');return out
        for r in rows:
            if not isinstance(r,dict) or not isinstance(r.get(key),str) or not r[key]:err(path,'Object with nonempty '+key+' required');continue
            if r[key] in out:err(path+'/'+r[key],'Duplicate ID')
            out[r[key]]=r
        return out
    if 'contract_extensions.json' in docs:err('contract_extensions.json','Typed129 uses explicit registered fields; free-text model extensions are not accepted')
    man=docs.get('design_manifest.json',{});si=docs.get('structural_interfaces.json',{});rs=docs.get('rotational_support.json',{})
    if man.get('submission_version')!=VERSION:err('design_manifest.json/submission_version','Exact same typed version required')
    bodies=index(man.get('instances'),'instance_id','design_manifest.json/instances')
    features=index(contract.get('features'),'id','submission_contract.json/features')
    connections=index(si.get('connections'),'id','structural_interfaces.json/connections')
    screws=index(si.get('installed_screws',[]),'id','structural_interfaces.json/installed_screws')
    purchase=docs.get('purchase_unit_groups.json',{}).get('units',[])
    for n,b in bodies.items():
        p='design_manifest.json/instances/'+n
        if b.get('body_class') not in BODY_CLASSES:err(p+'/body_class','Choose an exact body_class from the registry');continue
        if b.get('manufacturing') not in MANUFACTURING:err(p+'/manufacturing','Choose printed, purchased or supplied');continue
        if sorted(b.get('roles',[]))!=roles(b):err(p+'/roles','Roles must equal generated roles '+str(roles(b))+'; functional roles belong in stages/support, not names')
        if b['body_class']=='bearing_ring' and b['manufacturing']!='purchased':err(p,'Ball-bearing rings must belong to a purchased unit')
        if b['body_class'].startswith('motor_') and b['manufacturing']!='supplied':err(p,'Motor bodies use the supplied unit')
        units=[u['id'] for u in purchase if n in u.get('members',[])]
        if b['manufacturing']=='printed' and units:err(p,'Printed product body cannot also be a purchased unit member')
        if b['manufacturing']=='purchased' and len(units)!=1:err(p,'Purchased body needs exactly one purchase unit')
    if not any(b.get('manufacturing')=='printed' for b in bodies.values()):err('design_manifest.json/instances','Benchmark requires at least one printed product body for the printed-part strength criterion')
    for k,f in features.items():
        p='submission_contract.json/features/'+k
        if set(f)!={'id','body','type','faces'}:err(p,'Feature fields must be id, body, type, faces')
        if f.get('body') not in bodies or f.get('type') not in FEATURES:err(p,'Unknown body or feature type')
        refs=f.get('faces')
        if not isinstance(refs,list) or not refs or len(set(str(r) for r in refs))!=len(refs):err(p,'Distinct nonempty face bindings required');continue
        if any(not isinstance(r,str) or not r.startswith(str(f.get('body'))+':Face') or not r.rsplit(':Face',1)[-1].isdigit() or int(r.rsplit(':Face',1)[-1])<1 for r in refs):err(p,'Features must bind actual one-based faces of their own body')
    for k,c in connections.items():
        p='structural_interfaces.json/connections/'+k;law=LAWS.get(c.get('mechanism'))
        if law is None:err(p+'/mechanism','Unknown exact mechanism; allowed: '+', '.join(LAWS));continue
        if c.get('relation')!=law['relation'] or c.get('realization')!=law['realization']:err(p,'relation/realization must match the registered mechanism')
        # Geometry-dependent laws cannot authorize a fixed joint through free_dofs.
        if law['free_dofs'] is not None and sorted(c.get('free_dofs',[]))!=sorted(law['free_dofs']):err(p+'/free_dofs','Movement contradicts published law: '+str(law['free_dofs']))
        if law['free_dofs'] is None and c.get('free_dofs')!=[]:err(p+'/free_dofs','Geometry-dependent law uses [] as no designer-granted constraint; actual constraints are measured')
        fs=c.get('feature_ids')
        if not isinstance(fs,list) or len(fs)!=len(set(str(x) for x in fs)) or any(x not in features for x in fs or []):err(p+'/feature_ids','Distinct registered feature IDs required');continue
        actual={r for fid in fs for r in features[fid].get('faces',[])}
        expected={r for pair in c.get('mating_faces',[]) for r in pair}
        if actual!=expected:err(p+'/feature_ids','Features must cover exactly the declared mating faces')
        if c['mechanism'] not in ('rolling_bearing','supplied_motor','bolted') and not expected:err(p+'/mating_faces','Physical realization requires actual mating faces')
        frame=c.get('frame',{});axis=frame.get('axis',[]);x=frame.get('x_axis',[])
        def unit(v):return isinstance(v,list) and len(v)==3 and all(type(z) in (int,float) and math.isfinite(z) for z in v) and abs(sum(z*z for z in v)-1)<1e-7
        if not unit(axis) or not unit(x) or abs(sum(a*b for a,b in zip(axis,x)))>1e-7:err(p+'/frame','Explicit orthonormal axis and x_axis required; y=axis cross x')
        if c['mechanism']=='thread_engagement':
            matches=[s for s in screws.values() if {s.get('id'),s.get('thread',{}).get('receiver_face','').rsplit(':Face',1)[0]}=={c.get('a'),c.get('b')} and c.get('mating_faces')==[[s.get('thread',{}).get('screw_face'),s.get('thread',{}).get('receiver_face')]]]
            if len(matches)!=1:err(p,'Thread connection must bind exactly one installed screw/receiver pair')
    for b in rs.get('bearings',[]):
        p='rotational_support.json/bearings/'+str(b.get('bearing_id'))
        if b.get('geometry_model')!='plain_cylindrical_annuli':err(p+'/geometry_model','Declare plain_cylindrical_annuli; chamfered/detailed bearing rings are not permitted')
        if b.get('type') not in BALL_TYPES:err(p+'/type','Only registered ball-bearing types permitted')
        if b.get('internal_law')!='ideal_ball_bearing_revolute':err(p+'/internal_law','Declare published ideal_ball_bearing_revolute; no rolling balls/cage CAD')
        ring_ids=[b.get(k,{}).get('instance') for k in ('inner_ring','outer_ring')]
        if len([u for u in purchase if set(u.get('members',[]))==set(ring_ids)])!=1:err(p,'Exactly the two rings must form one purchased bearing unit')
        for key in ('inner_ring','outer_ring'):
            r=b.get(key,{})
            if r.get('axial_mode')!='located':err(p+'/'+key+'/axial_mode','Both rings must be axially retained relative to their own owner')
            if bodies.get(r.get('instance'),{}).get('body_class')!='bearing_ring':err(p+'/'+key,'Ring must have bearing_ring class')
            retain=r.get('retention_connections')
            if not isinstance(retain,dict) or set(retain)!={'positive','negative'}:err(p+'/'+key,'Explicit positive and negative axial retention connection references required');continue
            for sign,ids in retain.items():
                if not isinstance(ids,list) or not ids or any(i not in connections for i in ids):err(p+'/'+key+'/'+sign,'Nonempty known retention connection IDs required')
                elif not any(r['instance'] in (connections[i]['a'],connections[i]['b']) for i in ids):err(p+'/'+key+'/'+sign,'Retention chain must include the actual ring')
    # Early scope report; no silently unsupported path/orientation or common-axis assumption.
    if man.get('axis')!={'origin_mm':[0,0,0],'direction':[0,0,1]}:err('design_manifest.json/axis','This version supports the published common world-Z planetary benchmark')
    for op in docs.get('assembly_plan.json',{}).get('operations',[]):
        p='assembly_plan.json/operations/'+str(op.get('id'))
        if op.get('process_type') not in PROCESSES:err(p+'/process_type','Unknown/unimplemented process; exact registry value required')
        if any(k in op for k in ('rotation_path','orientation_path','helical_path')):err(p,'Rotating/helical assembly trajectories are outside this version; never discarded')
    if not errors:
        from typed_relations import compile_relations
        errors.extend(compile_relations(docs)['errors'])
    if not errors:
        from joint_contract170 import validate as validate_kinematics
        errors.extend(validate_kinematics(docs, hashes))
    return errors

def validate_geometry(ctx):
    """Verify feature claims against actual immutable STEP faces, before use."""
    docs=ctx['documents'];contract=docs.get('submission_contract.json')
    if not contract:return []
    errors=[];simple={'plane':'Plane','cylinder':'Cylinder','cone':'Cone','thread_receiver':'Cylinder','thread_shank':'Cylinder'}
    for f in contract['features']:
        for ref in f['faces']:
            n,i=ref.rsplit(':Face',1)
            shape=ctx['shapes'].get(n)
            if shape is None or not 1<=int(i)<=len(shape.Faces):errors.append(dict(feature=f['id'],reason='Face outside actual STEP inventory'));continue
            face=shape.Faces[int(i)-1]
            if face.Area<=0 or (f['type'] in simple and type(face.Surface).__name__!=simple[f['type']]):errors.append(dict(feature=f['id'],face=ref,reason='Declared feature contradicts measured CAD surface'))
    from bearing_proxy import validate_all
    measurements,issues=validate_all(ctx)
    ctx['_bearing_proxy_geometry']=measurements
    errors.extend(issues)
    return errors
