"""Shared public JSON schemas and dependency-free shape validation.

JSON Schema export and preflight use these same objects. Semantic references
and geometry remain separate checks. Unknown descriptive fields are retained.
"""
import math,re
ID={'type':'string','minLength':1}
NUMBER={'type':'number'}
VEC={'type':'array','items':NUMBER,'minItems':3,'maxItems':3}
IDS={'type':'array','items':ID,'uniqueItems':True}
FACE={'type':'string','pattern':r'^.+:Face[1-9][0-9]*$'}
PAIR={'type':'array','items':FACE,'minItems':2,'maxItems':2}
PATH={'type':'array','items':VEC,'minItems':2}
def obj(properties,required=None):return {'type':'object','properties':properties,'required':list(properties) if required is None else required}
def arr(items):return {'type':'array','items':items}
FRAME=obj({'origin_mm':VEC,'axis':VEC,'x_axis':VEC},['origin_mm','axis'])
ENVELOPE=obj({p+'_'+d+'_mm':{'type':'number','exclusiveMinimum':0} for p in ['tip','shaft','handle'] for d in ['radius','length']})
RECEIVER=obj({'id':ID,'face':FACE,'insertion_axis':VEC,'thread':{'enum':['M2','M3']},'insert_length_mm':{'type':'number','exclusiveMinimum':0},'installed_offset_mm':{'type':'number','minimum':0},'through':{'type':'boolean'},'installation_operation':ID,'purchase_unit':ID,'receiver_kind':{'enum':['helical_insert','native_thread'],'default':'helical_insert','description':'Explicit native_thread for a supplied built-in thread; omitted means separately installed helical_insert.'}},['id','face','insertion_axis','thread','insert_length_mm','installed_offset_mm','through','installation_operation','purchase_unit'])
HEAD=obj({'screw':ID,'shank_face':FACE,'head_face':FACE,'seat_face':FACE,'thread':ID})
THREAD=obj({'screw_face':FACE,'receiver_face':FACE,'insertion_axis':VEC,'screw_thread':ID,'receiver_thread':ID,'through':{'type':'boolean'}})
DRIVE_ID=dict(ID,description='Exact case-sensitive key from tools.json/tools; no aliases or prefixes. Invalid identifiers receive scoped naming-policy zeros, not inferred physical failures.',**{'x-identifier-registry':'tools.json#/tools','x-invalid-identifier-policy':'registered-naming-criterion-zero-v1'})
DRIVER=obj({'drive_id':DRIVE_ID,'tool_id':DRIVE_ID,'envelope':ENVELOPE})
CLAMP=obj({'id':ID,'connection_id':ID,'screw':ID,'receiver':ID,'target':ID,'members':dict(IDS,minItems=3),'axis':VEC,'thread_faces':PAIR,'contact_faces':arr(PAIR)})
CONNECTION=obj({'id':ID,'a':ID,'b':ID,'mechanism':ID,'mating_faces':arr(PAIR),'free_dofs':{'type':'array','items':{'enum':['tx','ty','tz','rx','ry','rz']},'uniqueItems':True},'frame':FRAME,'hardware':IDS,'fit_ids':IDS,'assembly_operation_ids':IDS})
OP=obj({'id':ID,'process_type':ID,'instances':IDS,'translation_path':PATH,'depends_on':IDS,'requires_connections':IDS,'removes_connections':IDS,'establishes_connections':IDS,'contact_interface_ids':IDS,'tool_axis':VEC,'tool_tip_path':PATH,'tool_withdrawal_tip_path':PATH},['id','process_type','instances','translation_path','depends_on','requires_connections','removes_connections','establishes_connections','contact_interface_ids'])
SCHEMAS={
 'design_manifest.json':obj({'instances':arr(obj({'instance_id':ID,'roles':IDS},['instance_id']))}),
 'structural_interfaces.json':obj({'profile_version':{'const':'mechascent-v2.0'},'assembly_step_sha256':{'type':'string','pattern':'^[a-f0-9]{64}$'},'connections':arr(CONNECTION),'nominal_inserts':arr(RECEIVER),'installed_screws':arr(obj({'id':ID,'insert_id':ID,'head':HEAD,'thread':THREAD,'driver':DRIVER})),'clamp_stacks':arr(CLAMP)},['profile_version','assembly_step_sha256','connections']),
 'fit_table.json':obj({'records':arr(obj({'interface_id':ID,'face_ids':PAIR},['interface_id','face_ids']))}),
 'assembly_plan.json':obj({'resources':IDS,'initial_states':{'type':'object','additionalProperties':obj({'presence':{'enum':['staged','present']},'offset_mm':VEC})},'assembly_units':arr(obj({'id':ID,'kind':{'enum':['purchased','custom']},'members':IDS,'initial_connections':IDS})),'final_requirements':obj({'occurrences':IDS,'connections':IDS,'logical_inserts':IDS}), 'operations':arr(OP)})
}

# Support records supplement, rather than reinterpret, the existing relationships.
# Every occurrence has an explicit motion role. No submitted rigid group is welded.
BAXIS=obj({'origin_mm':VEC,'direction':VEC})
BRING=obj({'instance':ID,'owner':ID,'seat_connection':ID,'axial_mode':{'enum':['located','floating']}})
BEARING=obj({'bearing_id':ID,'type':ID,'axis':BAXIS,'inner_ring':BRING,'outer_ring':BRING})
QUERY=obj({'id':ID,'instance':ID,'reference':ID,'axis':BAXIS})
SCHEMAS['rotational_support.json']=obj({
 'units':{'const':'mm'},'assembly_step_sha256':{'type':'string','pattern':'^[a-f0-9]{64}$'},
 'nominal_model':{'const':'bearing-support-rigid-v1'},
 'grounded':dict(IDS,minItems=1),'stationary':IDS,'rotating':dict(arr(QUERY),minItems=1),
 'hardware':IDS,'bearings':dict(arr(BEARING),minItems=1)})

HASH={'type':'string','pattern':'^[a-f0-9]{64}$'}
FULL_MANIFEST=obj({'assembly_step_sha256':HASH,'instances':arr(obj({'instance_id':ID,'roles':IDS,'material':ID})),
 'axis':BAXIS,'motor':obj({'instances':IDS}),
 'stages':arr(obj({'module_mm':{'type':'number','exclusiveMinimum':0},'sun':obj({'instance':ID,'teeth':{'type':'number','exclusiveMinimum':0}}),
                  'ring':obj({'instance':ID,'teeth':{'type':'number','exclusiveMinimum':0}}),
                  'planets':obj({'instances':dict(IDS,minItems=1),'teeth':{'type':'number','exclusiveMinimum':0}}),'carrier':ID})),
 'output_instance_id':ID,'output_insert_seat_ids':arr(FACE),'ground_interface':obj({'instance':ID,'inserts':IDS})})
SCHEMAS['purchase_unit_groups.json']=obj({'assembly_step_sha256':HASH,'units':arr(obj({'id':ID,'item_id':ID,'kind':ID,'members':dict(IDS,minItems=1)}))})
SCHEMAS['inertia_map.json']=obj({'assembly_step_sha256':HASH,'records':arr(obj({'instance_id':ID,'motion_owner':ID},['instance_id']))})
SCHEMAS['print_orientation.json']=obj({'assembly_step_sha256':HASH,'parts':arr(obj({'instance_id':ID,'suggested_up':VEC},['instance_id']))})
EXTERNAL_OP=obj({'id':ID,'process_type':ID,'instances':dict(IDS,minItems=1,maxItems=1),'translation_path':PATH,'tool_axis':VEC,'tool_tip_path':PATH,'tool_withdrawal_tip_path':PATH},['id','process_type','instances','translation_path'])
EXTERNAL_CLAMP=obj(CLAMP['properties'],[k for k in CLAMP['required'] if k!='connection_id'])
SCHEMAS['external_mounting.json']=obj({'assembly_step_sha256':HASH,'external_step_sha256':HASH,
 'groups':arr(obj({'kind':{'enum':['base','output']},'plate':ID,
  'interfaces':obj({'installed_screws':SCHEMAS['structural_interfaces.json']['properties']['installed_screws'],'clamp_stacks':arr(EXTERNAL_CLAMP)}),
  'operations':arr(EXTERNAL_OP)}))})

def validate(value,schema,path=''):
 errors=[]
 if 'anyOf' in schema:
  if not any(not validate(value, choice, path) for choice in schema['anyOf']):
   return [{'path':path,'reason':'Value matches none of the explicitly allowed schema alternatives'}]
 def fail(reason):errors.append({'path':path,'reason':reason})
 expected=schema.get('type')
 valid=(expected is None or {'object':isinstance(value,dict),'array':isinstance(value,list),'string':isinstance(value,str),'number':isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value),'boolean':isinstance(value,bool),'null':value is None}.get(expected,False))
 if not valid:fail('Expected '+str(expected));return errors
 if 'enum' in schema and value not in schema['enum']:fail('Value outside declared enum')
 if 'const' in schema and value!=schema['const']:fail('Wrong contract constant')
 if isinstance(value,dict):
  for key in schema.get('required',[]):
   if key not in value:errors.append({'path':path+'/'+key,'reason':'Required field absent'})
  for key,v in value.items():
   child=schema.get('properties',{}).get(key,schema.get('additionalProperties'))
   if child is False:errors.append({'path':path+'/'+key,'reason':'Unknown field in strict object'})
   elif isinstance(child,dict):errors+=validate(v,child,path+'/'+key)
 elif isinstance(value,list):
  if len(value)<schema.get('minItems',0) or len(value)>schema.get('maxItems',float('inf')):fail('Wrong array length')
  if schema.get('uniqueItems') and any(v in value[:i] for i,v in enumerate(value)):fail('Duplicate array item')
  for i,v in enumerate(value):
   if 'items' in schema:errors+=validate(v,schema['items'],path+'/'+str(i))
 elif isinstance(value,str):
  if len(value)<schema.get('minLength',0):fail('Empty identifier')
  if 'pattern' in schema and re.search(schema['pattern'],value) is None:fail('Invalid reference/string syntax')
 elif isinstance(value,(int,float)) and not isinstance(value,bool):
  if 'exclusiveMinimum' in schema and value<=schema['exclusiveMinimum']:fail('Number must exceed minimum')
  if 'minimum' in schema and value<schema['minimum']:fail('Number must meet minimum')
 return errors
