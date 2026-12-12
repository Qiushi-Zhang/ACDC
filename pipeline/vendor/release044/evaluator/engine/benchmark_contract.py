"""Full non-FEM admission. All records remain hypotheses until measured."""
import csv,math,re

def validate_full(source,docs,hashes,err):
    man=docs['design_manifest.json'];parts={r['instance_id']:r for r in man['instances']}
    for n,r in parts.items():
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',n):err('design_manifest.json/instances/'+n,'Portable occurrence ID required for evidence paths')
        if r.get('material') not in ['PLA','steel','aluminum','brass','supplied_motor']:err('design_manifest.json/instances/'+n,'Published material required')
    if man.get('assembly_step_sha256')!=hashes['assembly.step']:err('design_manifest.json/assembly_step_sha256','Exact STEP binding required')
    axis=man.get('axis',{})
    if axis.get('origin_mm')!=[0,0,0] or axis.get('direction')!=[0,0,1]:err('design_manifest.json/axis','Task datum is world Z through the origin')
    stages=man.get('stages')
    if not isinstance(stages,list) or not stages:err('design_manifest.json/stages','Explicit planetary stages required')
    else:
        for i,s in enumerate(stages):
            path=f'design_manifest.json/stages/{i}'
            try:
                ids=[s['sun']['instance'],s['ring']['instance'],s['carrier'],*s['planets']['instances']]
                if any(n not in parts for n in ids) or not s['planets']['instances']:raise ValueError('Known sun/ring/carrier/planet IDs required')
                if len(ids)!=len(set(ids)):raise ValueError('A stage needs distinct sun, ring, carrier and planet occurrences')
                for key in ['sun','ring','planets']:
                    v=s[key]['teeth']
                    if isinstance(v,bool) or not isinstance(v,int) or v<1:raise ValueError('Positive integer tooth counts required')
                m=s['module_mm']
                if isinstance(m,bool) or not isinstance(m,(int,float)) or not math.isfinite(m) or m<=0:raise ValueError('Positive module required')
            except (KeyError,TypeError,ValueError) as e:err(path,str(e))
    if len([r for r in parts.values() if 'MOTOR_ROTOR' in r.get('roles',[])])!=1:err('design_manifest.json/instances','Exactly one supplied motor rotor required')
    motors=[n for n,p in parts.items() if 'SUPPLIED' in p.get('roles',[])]
    if len(motors)!=2 or sum('MOTOR_STATOR' in parts[n].get('roles',[]) for n in motors)!=1 or sum('MOTOR_ROTOR' in parts[n].get('roles',[]) for n in motors)!=1:
        err('design_manifest.json/instances','Only the two supplied motor representations may be sourcing/mass-exempt')
    if set(man.get('motor',{}).get('instances',[]))!=set(motors):err('design_manifest.json/motor/instances','Supplied-unit inventory differs from the motor representations')
    if any('CUSTOM_PRINTED' in parts[n].get('roles',[]) for n in motors):err('design_manifest.json/instances','Custom material cannot be classified as supplied motor')
    ground=man.get('ground_interface',{})
    if ground.get('instance') not in parts or not isinstance(ground.get('inserts'),list):err('design_manifest.json/ground_interface','Explicit fixture owner and nominal receivers required')
    inserts={r['id']:r for r in docs['structural_interfaces.json']['nominal_inserts']}
    if any(n not in inserts for n in ground.get('inserts',[])):err('design_manifest.json/ground_interface/inserts','Unknown mounting insert')
    for name,key in [('purchase_unit_groups.json','units'),('inertia_map.json','records'),('print_orientation.json','parts')]:
        if not isinstance(docs[name].get(key),list):err(name+'/'+key,'Explicit record array required')
        if docs[name].get('assembly_step_sha256')!=hashes['assembly.step']:err(name+'/assembly_step_sha256','Exact STEP binding required')
    for name,fields in [('bom.csv',['instance_id','kind','material','source_url']),('purchase_bom.csv',['item_id','description','supplier','sku','variant','quantity','occurrence_ids','source_url','source_evidence'])]:
        with (source/name).open(newline='') as f:
            reader=csv.DictReader(f);rows=list(reader)
            if not set(fields)<=set(reader.fieldnames or []):err(name,'Required columns: '+','.join(fields))
            docs[name]=rows
    bom=docs['bom.csv'];ids=[r.get('instance_id') for r in bom]
    if len(ids)!=len(set(ids)) or set(ids)!=set(parts):err('bom.csv','Exactly one row per STEP occurrence required')
    for row in bom:
        p=parts.get(row.get('instance_id'))
        if not p:continue
        supplied='SUPPLIED' in p.get('roles',[])
        printed='CUSTOM_PRINTED' in p.get('roles',[])
        expected='supplied_motor' if supplied else 'printed' if printed else 'purchased'
        if row.get('kind')!=expected or row.get('material')!=p.get('material'):err('bom.csv/'+row['instance_id'],'BOM classification/material differs from manifest')
    purchases=docs['purchase_bom.csv'];pids=[]
    for i,row in enumerate(purchases):
        pids.append(row.get('item_id'))
        if not row.get('item_id') or not row.get('quantity','').isdigit() or int(row['quantity'])<=0:err('purchase_bom.csv/'+str(i),'Identity and positive integer quantity required')
    if len(pids)!=len(set(pids)):err('purchase_bom.csv','Duplicate product row identities')
    external_ids=validate_mounting(docs,parts,inserts,hashes,err)
    base=next((g for g in docs.get('external_mounting.json',{}).get('groups',[]) if isinstance(g,dict) and g.get('kind')=='base'),{})
    try:
        mounted={inserts[s['insert_id']]['face'].rsplit(':Face',1)[0] for s in base['interfaces']['installed_screws']}
        if set(docs['rotational_support.json']['grounded'])!=mounted:err('rotational_support.json/grounded','Every grounded body must have a bound external fixture attachment; no extra grounded gear members')
    except (KeyError,TypeError):err('external_mounting.json','Complete base grounding bindings required')
    unitids=[];covered=[]
    for i,u in enumerate(docs['purchase_unit_groups.json'].get('units',[])):
        path='purchase_unit_groups.json/units/'+str(i)
        if not isinstance(u,dict):err(path,'Unit object required');continue
        unitids.append(u.get('id'))
        if not isinstance(u.get('id'),str) or not u['id']:err(path,'Unit identity required')
        if u.get('item_id') not in pids:err(path,'Known purchase item_id required')
        if not isinstance(u.get('kind'),str) or not u['kind']:err(path,'Explicit component kind required')
        if not isinstance(u.get('members'),list) or not u['members'] or any(not isinstance(n,str) or n not in parts and n not in inserts and n not in external_ids for n in u['members']):err(path,'Known physical/logical unit members required')
        else:covered.extend(u['members'])
    if len(unitids)!=len(set(unitids)):err('purchase_unit_groups.json','Duplicate unit identities')
    from purchase_inventory import classify
    purchase=classify(docs,external_ids)
    docs['_purchase_inventory']=purchase
    for problem in purchase['problems']:err('purchase_unit_groups.json',str(problem))
    motion=docs['inertia_map.json'].get('records',[])
    mids=[r.get('instance_id') for r in motion if isinstance(r,dict)]
    if len(mids)!=len(motion) or len(mids)!=len(set(mids)) or set(mids)!=set(parts):err('inertia_map.json','Exactly one hypothesis per physical occurrence required')
    printids=[r.get('instance_id') for r in docs['print_orientation.json'].get('parts',[]) if isinstance(r,dict)]
    required_print={n for n,p in parts.items() if 'CUSTOM_PRINTED' in p.get('roles',[])}
    if len(printids)!=len(set(printids)) or set(printids)!=required_print:err('print_orientation.json','Exactly one orientation hypothesis per printed occurrence required')

def validate_mounting(docs,parts,inserts,hashes,err):
    record=docs.get('external_mounting.json',{});groups=record.get('groups',[]);screws=set();external=set()
    if record.get('assembly_step_sha256')!=hashes['assembly.step'] or record.get('external_step_sha256')!=hashes.get('external_mounting.step'):err('external_mounting.json','Bind both immutable product and external STEP hashes')
    if not isinstance(groups,list) or sorted(g.get('kind','') for g in groups if isinstance(g,dict))!=['base','output']:err('external_mounting.json/groups','Exactly one base and one output group required');return screws
    for i,g in enumerate(groups):
        path=f'external_mounting.json/groups/{i}'
        try:
            plate=g['plate'];si=g['interfaces'];rows=si['installed_screws'];clamps=si['clamp_stacks'];ops=g['operations']
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',plate) or plate in parts or plate in external:raise ValueError('Distinct portable external plate ID required')
            external.add(plate)
            ids=[s['id'] for s in rows]
            if not ids or len(ids)!=len(set(ids)) or any(n in parts or n in external for n in ids):raise ValueError('Distinct external screw IDs required')
            external.update(ids);screws.update(ids)
            if sorted(c['screw'] for c in clamps)!=sorted(ids):raise ValueError('One complete clamp stack per external screw required')
            if sorted(n for o in ops for n in o['instances'])!=sorted([plate]+ids):raise ValueError('Place each external member once')
            for s in rows:
                r=inserts[s['insert_id']];owner=r['face'].rsplit(':Face',1)[0]
                if s['head']['screw']!=s['id'] or s['head']['seat_face'].rsplit(':Face',1)[0]!=plate:raise ValueError('External screw must seat on its external plate')
                if s['thread']['receiver_face']!=r['face'] or s['thread']['receiver_thread']!=r['thread'] or s['thread']['screw_thread']!=r['thread']:raise ValueError('External screw thread must bind its nominal insert')
                if s['head']['thread']!=r['thread'] or s['thread']['through']!=r['through'] or s['thread']['insertion_axis']!=r['insertion_axis']:raise ValueError('External screw nominal convention differs from receiver')
                c=next(c for c in clamps if c['screw']==s['id'])
                if c['members']!=[s['id'],plate,owner] or c['receiver']!=owner or c['target']!=plate:raise ValueError('External clamp must connect screw, plate and receiving body')
                if c['thread_faces']!=[s['thread']['screw_face'],r['face']]:raise ValueError('Clamp thread references differ')
                if len(c['contact_faces'])!=2 or any([f.rsplit(':Face',1)[0] for f in pair]!=c['members'][j:j+2] for j,pair in enumerate(c['contact_faces'])):raise ValueError('Clamp contacts must bind adjacent members')
            for op in ops:
                if len(op['instances'])!=1 or len(op['translation_path'])<2 or op['translation_path'][-1]!=[0,0,0]:raise ValueError('Complete singleton translation ending at assembled pose required')
                if op['instances'][0] in ids:
                    # Same continuity rule as product assembly, checked below by
                    # the public geometry-backed tool procedure consumer as well.
                    from tool_procedure import working_path,continuity_issue
                    from assembly_contract import vec
                    for key in ['tool_tip_path','tool_withdrawal_tip_path']:
                        if not isinstance(op.get(key),list) or len(op[key])<2 or not all(vec(p) for p in op[key]):raise ValueError('Complete external tool entry and withdrawal required')
                    if not vec(op.get('tool_axis')) or sum(x*x for x in op['tool_axis'])==0:raise ValueError('Nonzero external tool axis required')
                    if continuity_issue(op):raise ValueError('External tool procedure is discontinuous')
        except (KeyError,TypeError,ValueError,StopIteration,ImportError) as e:err(path,str(e))
    return screws
