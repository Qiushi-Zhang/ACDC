"""Schema exports generated from the same vocabulary as the executable gate."""
from copy import deepcopy
from schemas import SCHEMAS,FULL_MANIFEST,obj,arr,ID,IDS,HASH,FACE
from typed_registry import VERSION,BODY_CLASSES,MANUFACTURING,FEATURES,PROCESSES,BALL_TYPES,LAWS

def documents():
    result=deepcopy(SCHEMAS)
    from joint_schema170 import schema as joint_schema
    result['operating_kinematics.json']=joint_schema()
    result['design_manifest.json']=deepcopy(FULL_MANIFEST)
    man=result['design_manifest.json']
    man['properties']['submission_version']={'const':VERSION};man['required'].append('submission_version')
    body=man['properties']['instances']['items']
    body['properties'].update(body_class={'enum':list(BODY_CLASSES)},manufacturing={'enum':list(MANUFACTURING)})
    body['required']+=['body_class','manufacturing']
    si=result['structural_interfaces.json'];c=si['properties']['connections']['items']
    c['properties'].update(mechanism={'enum':list(LAWS)},relation={'enum':sorted({v['relation'] for v in LAWS.values()})},
        realization={'enum':sorted({v['realization'] for v in LAWS.values()})},feature_ids=IDS)
    c['required']+=['relation','realization','feature_ids'];c['properties']['frame']['required'].append('x_axis')
    b=result['rotational_support.json']['properties']['bearings']['items']
    b['properties']['type']={'enum':list(BALL_TYPES)};b['properties']['internal_law']={'const':'ideal_ball_bearing_revolute'};b['required'].append('internal_law')
    b['properties']['geometry_model']={'const':'plain_cylindrical_annuli', 'description':'Two plain cylindrical annuli with flat ends; no chamfers, fillets, grooves, raceway detail, rolling balls or cage. Coaxial rings have equal axial intervals and a protected radial gap.'}
    b['required'].append('geometry_model')
    for key in ('inner_ring','outer_ring'):
        r=b['properties'][key];r['properties']['axial_mode']={'const':'located'}
        r['properties']['retention_connections']=obj({'positive':dict(IDS,minItems=1),'negative':dict(IDS,minItems=1)})
        if 'retention_connections' not in r['required']:r['required'].append('retention_connections')
    result['assembly_plan.json']['properties']['operations']['items']['properties']['process_type']={'enum':list(PROCESSES)}
    plan=result['assembly_plan.json']['properties']
    plan['assembly_units']['description']='Declared handling units; purchased motor/ball-bearing units must be verified. Custom components require their preceding assembly operations. Grouping never welds operating joints.'
    op=plan['operations']['items']['properties']
    # Base schemas reuse IDS/path objects. Detach before adding field-specific
    # prose so fit IDs and tool-tip coordinates do not acquire body semantics.
    op['instances']=deepcopy(op['instances'])
    op['translation_path']=deepcopy(op['translation_path'])
    op['instances']['description']='All physical occurrences moving together at the same fixed-orientation translation; list member IDs, not a unit ID. Already assembled components retain individual solids and joints.'
    op['translation_path']['description']='Complete piecewise-linear world-frame offsets of the submitted final CAD. Whole-body continuous collision checks include every already-present obstacle and receiver. Nominal touching is allowed; actual material penetration is not waived.'
    result['submission_contract.json']=obj({'version':{'const':VERSION},'assembly_step_sha256':HASH,
        'features':arr(dict(obj({'id':ID,'body':ID,'type':{'enum':list(FEATURES)},'faces':dict(arr(FACE),minItems=1,uniqueItems=True)}),additionalProperties=False)),
        'assembly_path_model':{'const':'piecewise_linear_translation_world_mm'},
        'holding_model':{'const':'ideal_external_assembly_holding_only'}})
    result['submission_contract.json']['additionalProperties']=False
    # Authoritative records are closed; an ignored alternative joint/body field is unsafe.
    stage=man['properties']['stages']['items']
    stage['properties']['pressure_angle_deg']={'type':'number','exclusiveMinimum':0}
    closed=[body,c,c['properties']['frame'],b,b['properties']['inner_ring'],b['properties']['outer_ring'],stage,
            stage['properties']['sun'],stage['properties']['ring'],stage['properties']['planets'],
            result['assembly_plan.json']['properties']['operations']['items']]
    for record in closed:record['additionalProperties']=False
    for schema in result.values():schema['$schema']='https://json-schema.org/draft/2020-12/schema'
    return result
