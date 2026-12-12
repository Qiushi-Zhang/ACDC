"""Bounded metadata interpretation; original CAD, criteria and claims are preserved.

This maps alternative declarations to the checker's data contract. It does not
invent retention, prove rigidity, modify geometry, execute submitted code, or
award scores. Physical checks still operate on actual referenced CAD entities.
"""
import copy,json,shutil,re
from pathlib import Path
from common import ROOT,read,write,sha,command

FILES=['design_manifest.json','rotational_support.json','fit_table.json','bom.csv',
       'purchase_bom.csv','structural_interfaces.json','assembly_plan.json','inertia_map.json']

from canonical_format import metadata_errors,bearing_errors

def bearings_canonical(rs):
    return not bearing_errors(rs)

def needs_mapping(man,rs,fits):
    return bool(metadata_errors(man,rs,fits))

def member_groups(rs):
    """Decode declared groups only; never infer ownership or discard duplicates."""
    raw=rs['rigid_groups']
    if isinstance(raw,dict): rows=list(raw.items())
    elif isinstance(raw,list):
        rows=[]
        for row in raw:
            if not isinstance(row,dict) or not isinstance(row.get('id'),str):
                raise ValueError('Rigid group record requires a string id')
            rows.append((row['id'],row))
    else: raise ValueError('Rigid groups must be an object or list of id/member records')
    groups={}
    for key,value in rows:
        if not isinstance(key,str) or not key or key in groups:
            raise ValueError('Invalid or duplicate rigid group id')
        if isinstance(value,dict):
            if 'members' in value and 'instances' in value and value['members']!=value['instances']:
                raise ValueError('Conflicting rigid group member aliases')
            value=value.get('instances',value.get('members'))
        if not isinstance(value,list) or any(not isinstance(x,str) or not x for x in value):
            raise ValueError('Rigid group members must be occurrence strings')
        if len(value)!=len(set(value)):raise ValueError('Duplicate member in rigid group')
        groups[key]=list(value)
    return groups

def declared_bearing_solids(b):
    if 'solids' in b and 'instances' in b and b['solids']!=b['instances']:
        raise ValueError('Conflicting bearing occurrence aliases')
    return b.get('solids',b.get('instances',[]))

def compact_geometry(inventory):
    return {'parts':[{k:v for k,v in p.items() if k not in ['faces','envelope']}|{'cylinders':[f for f in p['faces'] if f['type']=='Cylinder']} for p in inventory['parts']]}

def validate_mapping(original,patch,inventory):
    # Unresolved fit rows are criterion evidence, not a whole-evaluator crash.
    # Do not discard any row or turn an unknown physical interface into a pass.
    fit_issues={}
    raw_rows=original[2].get('records',original[2].get('interfaces',[]))
    for issue in patch.get('unresolved',[]):
        m=re.match(r'^fit_table[.]json#/(?:interfaces|records)/(\d+)(?:[ /(:]|$)',str(issue))
        if not m or int(m[1])>=len(raw_rows):raise ValueError('Unresolved metadata interpretation: '+str(issue))
        fit_issues.setdefault(int(m[1]),[]).append(issue)
    man,rs,fits=copy.deepcopy(original)
    parts={p['instance_id']:p for p in inventory['parts']};ids=set(parts)
    declared={r['instance_id'] for r in man['instances']}
    if ids!=declared:raise ValueError('CAD/manifest occurrence identity mismatch')
    groups=member_groups(rs)
    def references(row):
        refs=row.get('evidence',[])
        if not refs:raise ValueError('Interpretation needs source JSON-pointer evidence')
        docs={'design_manifest.json':original[0],'rotational_support.json':original[1],'fit_table.json':original[2],'cad_geometry.json':compact_geometry(inventory)}
        for ref in refs:
            file,pointer=ref.split('#',1)
            if file not in docs or not pointer.startswith('/'):raise ValueError('Invalid source evidence reference')
            obj=docs[file]
            for key in pointer[1:].split('/'):
                key=key.replace('~1','/').replace('~0','~')
                obj=obj[int(key)] if isinstance(obj,list) else obj[key]
            if obj is None:raise ValueError('Null evidence reference')
    def owner(id):
        found=[g for g,v in groups.items() if id in v]
        if len(found)!=1:raise ValueError('Nonunique nominal owner '+id)
        return found[0]
    seen=set()
    for row in patch.get('stage_carriers',[]):
        references(row);index=row['stage_index'];chosen=row['carrier']
        if index in seen or not isinstance(index,int) or not 0<=index<len(man['stages']):raise ValueError('Invalid stage mapping')
        seen.add(index);current=man['stages'][index]['carrier'];members=current if isinstance(current,list) else [current]
        if chosen not in members or chosen not in ids:raise ValueError('Carrier representative must be an original declared member')
        if len({owner(id) for id in members})!=1:raise ValueError('Carrier members lack one declared nominal rigid group')
        required=man['stages'][index+1]['sun'] if index+1<len(man['stages']) else man['output_instance_id']
        if required in members and chosen!=required:raise ValueError('Representative must preserve the explicitly connected next sun/output')
        man['stages'][index]['carrier']=chosen
    if any(not isinstance(s['carrier'],str) for s in man['stages']):raise ValueError('Incomplete carrier mapping')
    bearing_ids={r['instance_id'] for r in man['instances'] if 'BEARING' in r.get('roles',[])}
    for row in patch.get('bearing_group_assignments',[]):
        references(row);id=row['instance_id'];group=row['group']
        if id not in bearing_ids or group not in groups:raise ValueError('Only existing bearing occurrences may fill missing group membership')
        existing=[g for g,v in groups.items() if id in v]
        if existing and existing!=[group]:raise ValueError('Interpretation cannot change an already declared owner')
        if not existing:groups[group].append(id)
    if not bearings_canonical(rs):
        bearings=copy.deepcopy(patch.get('bearings',[]));covered=[];names=set()
        original_bearings={b['bearing_id']:b for b in rs.get('bearings',[])}
        if original_bearings and set(original_bearings)!={b['bearing_id'] for b in bearings}:raise ValueError('Cannot change originally declared bearing unit coverage')
        for b in bearings:
            references(b)
            declared=original_bearings.get(b['bearing_id'])
            if declared:
                if set(declared_bearing_solids(declared))!=set(b['solids']):raise ValueError('Cannot replace original bearing solids')
                for k,v in declared.items():b.setdefault(k,v)
            if b['bearing_id'] in names:raise ValueError('Duplicate bearing ID')
            names.add(b['bearing_id']);covered+=b['solids']
            if not set(b['solids'])<=bearing_ids:raise ValueError('Bearing map contains nonbearing CAD instances')
            if b.get('type')!='single_row_deep_groove':raise ValueError('Unsupported bearing constraint type; do not substitute')
            for side in ['inner_ring','outer_ring']:
                ring=b[side];id=ring['instance'];group=ring['owner_group']
                if id not in b['solids'] or owner(id)!=group:raise ValueError('Ring/group identity mismatch')
                if not any(f['type']=='Cylinder' for f in parts[id]['faces']):raise ValueError('Ring has no actual cylindrical geometry')
            if b['inner_ring']['instance']==b['outer_ring']['instance']:raise ValueError('Distinct physical rings required')
            center=parts[b['inner_ring']['instance']]['center_mm'];b['axis_xy_mm']=center[:2]
        if set(covered)!=bearing_ids or len(covered)!=len(set(covered)):raise ValueError('Incomplete/duplicate bearing occurrence coverage')
        rs['bearings']=bearings
    rs['rigid_groups']=groups
    for id in ids:
        if id not in bearing_ids:owner(id)
    original_rows=fits.get('records',fits.get('interfaces',[]));mapped={r['index']:r for r in patch.get('fits',[])}
    if len(mapped)!=len(patch.get('fits',[])):raise ValueError('Duplicate fit mapping')
    new=[]
    for index,row in enumerate(original_rows):
        row=copy.deepcopy(row)
        if 'hole_occurrence' not in row or 'shaft_occurrence' not in row:
            if index in fit_issues or index not in mapped:
                row['interpretation_error']='; '.join(fit_issues.get(index,['No validated cylindrical occurrence-pair mapping']))
                new.append(row);continue
            m=mapped[index];references(m);a=m['hole_occurrence'];b=m['shaft_occurrence']
            if a==b or a not in ids or b not in ids:raise ValueError('Invalid mating pair')
            if set([a,b])!=set(row.get('occurrences',row.get('instances',[]))):raise ValueError('Fit mapping must preserve the submitted occurrence pair')
            row.update(hole_occurrence=a,shaft_occurrence=b)
        row.setdefault('type',row.get('fit_type',row.get('fit_class','')))
        if 'signed_cad_offset_mm' in row and str(row.get('offset_basis','')).strip().lower().startswith('diametral'):row.setdefault('cad_offset_mm',row['signed_cad_offset_mm'])
        new.append(row)
    fits['records']=new
    return man,rs,fits

def prepare(source,stage,allow):
    man=read(source/'design_manifest.json');rs=read(source/'rotational_support.json');fits=read(source/'fit_table.json')
    if not needs_mapping(man,rs,fits):
        stage.mkdir(parents=True,exist_ok=False)
        write(stage/'normalization.json',dict(original_source=str(source),derived_source=str(source),
              identity_mapping=True,geometry_unchanged=True,agent_call_required=False))
        return source
    stage.mkdir(parents=True,exist_ok=False)
    if not allow:raise ValueError('Noncanonical metadata requires a bounded Astra-high interpretation; rerun with --allow-interpretation')
    inp=stage/'inputs';inp.mkdir()
    for file in FILES:
        if (source/file).is_file():shutil.copy2(source/file,inp/file)
    # Existing CAD pass can extract an actual inventory before downstream
    # scalar-carrier and top-level bearing ownership interpretation is required.
    command([ROOT/'cad.py',source,stage/'raw_cad','--inventory-only'],stage/'raw_cad.log',timeout=1200,cad=True)
    inventory=read(stage/'raw_cad/inventory.json')
    compact=compact_geometry(inventory)
    write(inp/'cad_geometry.json',compact)
    prompt=(ROOT/'rules/metadata_interpretation_prompt.txt').read_text();(stage/'prompt.txt').write_text(prompt)
    cached=None
    hashes={str(f.relative_to(inp)):sha(f) for f in inp.rglob('*') if f.is_file()}
    # Same evaluation's prior attempts only; exact evidence and prompt identity.
    for candidate in sorted(stage.parent.parent.glob('*/input_interpretation')):
        if candidate==stage or not (candidate/'request.json').is_file():continue
        response=candidate/'workspace/metadata_mapping.json'
        if not response.is_file():continue
        request=read(candidate/'request.json')
        if request.get('model')!='gpt-6-astra' or request.get('reasoning_effort')!='high':continue
        if request.get('prompt')!=prompt or request.get('input_hashes')!=hashes:continue
        if any(not (candidate/'inputs'/f).is_file() or sha(candidate/'inputs'/f)!=h for f,h in hashes.items()):continue
        if read(candidate/'status.json').get('status')!='COMPLETE':continue
        cached=candidate;break
    if cached:
        (stage/'workspace').mkdir(exist_ok=True)
        shutil.copy2(cached/'workspace/metadata_mapping.json',stage/'workspace/metadata_mapping.json')
        write(stage/'cache_reuse.json',{'source':str(cached),'mapping_sha256':sha(stage/'workspace/metadata_mapping.json'),'input_hashes':hashes,'additional_model_tokens':0,'original_usage_record':str(cached/'usage.json')})
    else:
        from agent import call
        call(stage,prompt)
    patch=read(stage/'workspace/metadata_mapping.json')
    interpreted=validate_mapping((man,rs,fits),patch,inventory)
    derived=stage/'normalized_source';shutil.copytree(source,derived)
    original_hashes={str(p.relative_to(source)):sha(p) for p in source.rglob('*') if p.is_file()}
    for file,value in zip(['design_manifest.json','rotational_support.json','fit_table.json'],interpreted):write(derived/file,value)
    for file in ['assembly.step','assembly.FCStd']:
        if sha(derived/file)!=sha(source/file):raise ValueError('Geometry changed during metadata interpretation')
    if original_hashes!={str(p.relative_to(source)):sha(p) for p in source.rglob('*') if p.is_file()}:raise ValueError('Original source modified')
    write(stage/'normalization.json',dict(original_source=str(source),original_hashes=original_hashes,
          derived_source=str(derived),metadata_mapping=patch,geometry_unchanged=True,
          interpretation_scope='Alternative metadata representation only. Ownership and rigidity are nominal designer hypotheses; programs independently check actual seats, clearances, support, and loads. No geometry/criteria/score changes.',
          limitations=['Valid source references establish provenance, not physical truth. Downstream geometric/engineering checks remain necessary.']))
    return derived
