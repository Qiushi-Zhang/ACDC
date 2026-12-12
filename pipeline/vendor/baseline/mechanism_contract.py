"""Validate intended mechanism metadata, never certify its physical adequacy."""
import math,re

DOFS={'tx','ty','tz','rx','ry','rz'}
STANDARD={'FIXED':set(),'REVOLUTE':{'rz'},'CYLINDRICAL':{'tz','rz'},'PRISMATIC':{'tz'}}
MECHANISMS={'integral','form_closure','bolted','interference_fit','rolling_bearing','gear_mesh','supplied_motor','other'}

def vector(value,name):
    if not isinstance(value,list)or len(value)!=3 or any(isinstance(v,bool)or not isinstance(v,(int,float))or not math.isfinite(v)for v in value):
        raise ValueError(name+': finite 3-vector required')
    return value

def validate(doc,manifest,support,plan,fits,step_sha256,inventory=None,fixture_ids=(),tool_ids=()):
    errors=[];unsupported=[]
    def result():
        return dict(format_valid=not errors,errors=errors,requires_additional_adapter=unsupported,
                    engineering_verdict=None,scope='Intent, identity and reference consistency only; independent engineering verification remains required')
    for name,value in [('structural_interfaces',doc),('design_manifest',manifest),('rotational_support',support),('assembly_plan',plan),('fit_table',fits)]:
        if not isinstance(value,dict):errors.append(name+': object required')
    if errors:return result()
    collections=[('instances',manifest.get('instances'),'instance_id'),('operations',plan.get('operations'),'id'),
        ('fits',fits.get('records',fits.get('interfaces',[])),'interface_id'),
        ('assumptions',doc.get('assumptions',[]),'id'),('connections',doc.get('connections'),'id')]
    for name,rows,key in collections:
        if not isinstance(rows,list):errors.append(name+': list required');continue
        seen_ids=set()
        for index,row in enumerate(rows):
            prefix=name+'['+str(index)+']: '
            if not isinstance(row,dict):errors.append(prefix+'object required');continue
            value=row.get(key)
            if not isinstance(value,str) or not value or len(value)>200:
                errors.append(prefix+'nonempty bounded '+key+' required');continue
            if value in seen_ids:errors.append(prefix+'duplicate '+key+' '+value)
            seen_ids.add(value)
    if errors:return result()
    for c in doc['connections']:
        prefix=c['id']+': '
        for key in ['a','b','type','mechanism']:
            if not isinstance(c.get(key),str):errors.append(prefix+key+' must be a string')
        for key in ['free_dofs','hardware','fit_ids','assembly_operation_ids','assumption_ids']:
            values=c.get(key)
            if not isinstance(values,list) or any(not isinstance(v,str) for v in values):errors.append(prefix+key+' must be a list of string references')
        if not isinstance(c.get('frame'),dict):errors.append(prefix+'frame object required')
    if errors:return result()
    ids={x['instance_id']for x in manifest['instances']}
    operations={x['id']for x in plan['operations']}
    fit_ids={x['interface_id']for x in fits.get('records',fits.get('interfaces',[]))}
    assumptions={x.get('id'):x for x in doc.get('assumptions',[])}
    if any(not isinstance(k,str)or not k for k in assumptions) or len(assumptions)!=len(doc.get('assumptions',[])):errors.append('Assumption IDs must be unique and nonempty')
    for key,a in assumptions.items():
        if any(not a.get(k)for k in ['scope','model','applicability_evidence','excluded_behavior']):errors.append(str(key)+': incomplete scoped assumption')
    if doc.get('contract_version')!='mechanism-v2':errors.append('Expected contract_version mechanism-v2')
    if doc.get('assembly_step_sha256')!=step_sha256:errors.append('STEP hash mismatch')
    seen=set();known_faces={p['instance_id']:{f['face']for f in p['faces']}for p in inventory['parts']}if inventory else None
    if known_faces is not None and set(known_faces)!=ids:errors.append('CAD occurrence inventory differs from manifest identities')
    for c in doc.get('connections',[]):
        key=c.get('id');prefix=str(key)+': '
        if not isinstance(key,str)or not key or key in seen:errors.append(prefix+'duplicate/missing connection ID')
        seen.add(key)
        if c.get('a')not in ids or c.get('b')not in ids or c.get('a')==c.get('b'):errors.append(prefix+'two distinct existing endpoint occurrences required')
        freedoms=c.get('free_dofs')
        if not isinstance(freedoms,list)or any(x not in DOFS for x in freedoms)or len(set(freedoms))!=len(freedoms):errors.append(prefix+'invalid free_dofs')
        elif c.get('type')in STANDARD and set(freedoms)!=STANDARD[c['type']]:errors.append(prefix+'type/free_dofs conflict')
        elif c.get('type')not in STANDARD and c.get('type')not in ['GEAR_MESH','GENERAL']:errors.append(prefix+'unknown joint type')
        try:
            frame=c['frame'];vector(frame['origin_mm'],'origin_mm');axis=vector(frame['axis'],'axis');norm=math.sqrt(sum(v*v for v in axis))
            if abs(norm-1)>1e-7:raise ValueError('unit axis required')
            if 'x_axis'in frame:
                x=vector(frame['x_axis'],'x_axis')
                if abs(sum(a*b for a,b in zip(axis,x)))>1e-7 or abs(sum(a*a for a in x)-1)>1e-7:raise ValueError('orthonormal local axes required')
            if set(freedoms or [])&{'tx','ty','rx','ry'} and 'x_axis'not in frame:raise ValueError('nonaxisymmetric freedom needs x_axis')
        except (KeyError,TypeError,ValueError)as e:errors.append(prefix+'invalid frame: '+str(e))
        if c.get('mechanism')not in MECHANISMS:errors.append(prefix+'unknown physical mechanism')
        if c.get('mechanism')=='other' or c.get('type')=='GENERAL':
            if not c.get('explanation'):errors.append(prefix+'general mechanism requires explanation')
            unsupported.append(key)
        for field,domain in [('hardware',ids),('fit_ids',fit_ids),('assembly_operation_ids',operations),('assumption_ids',set(assumptions))]:
            values=c.get(field)
            if not isinstance(values,list)or any(v not in domain for v in values)or len(values)!=len(set(values)):errors.append(prefix+'invalid '+field+' references')
        pairs=c.get('mating_faces')
        if not isinstance(pairs,list):errors.append(prefix+'mating_faces list required');continue
        for pair in pairs:
            if not isinstance(pair,list)or len(pair)!=2:errors.append(prefix+'mating_faces entries must be pairs');continue
            owners=[]
            for ref in pair:
                match=re.fullmatch(r'(.+):Face([1-9][0-9]*)',ref)if isinstance(ref,str)else None
                if not match:errors.append(prefix+'invalid face reference');continue
                owner,index=match[1],int(match[2]);owners.append(owner)
                if owner not in ids or known_faces is not None and index not in known_faces.get(owner,set()):errors.append(prefix+'unknown CAD face '+ref)
            if set(owners)!={c.get('a'),c.get('b')}:errors.append(prefix+'mating faces must belong to the endpoint pair')
    if not seen:errors.append('At least one connection required')
    for op in plan['operations']:
        completed=op.get('completes_joints',[])
        if not isinstance(completed,list) or any(not isinstance(v,str) or v not in seen for v in completed):
            errors.append(op['id']+': completes_joints must reference declared connection IDs')
    if 'external_mounts' in plan:
        from mounting_contract import validate as validate_mounting
        counts={p['instance_id']:len(p['faces']) for p in inventory['parts']} if inventory else None
        mounting=validate_mounting(plan,ids,set(fixture_ids),
            [r['interface_id'] for r in fits.get('records',fits.get('interfaces',[]))],set(tool_ids),counts)
        errors.extend('external_mounts['+str(e['entry'])+'].'+e['field']+': '+e['reason'] for e in mounting['errors'])
    from bearing_attachments import validate as validate_attachments
    errors.extend(validate_attachments(doc,support))
    return {'format_valid':not errors,'errors':errors,'requires_additional_adapter':unsupported,
            'engineering_verdict':None,'scope':'Intent, identity and reference consistency only; constraints and assumptions still require independent verification.'}
