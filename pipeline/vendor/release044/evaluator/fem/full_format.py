"""Typed full-format adaptations. Original submission files are never rewritten."""
import copy,json,hashlib
from pathlib import Path
from config import MATERIALS

def verify_document_bindings(source, docs, packet=None):
 """Bind canonical documents to worker-verified bytes, without adding fields.

 Full-format schemas need not repeat the STEP digest on every document. The
 internal admission packet binds each exact file instead. Legacy standalone
 extraction still requires the original per-document declarations.
 """
 source=Path(source).resolve()
 def bound(name):
  p=(source/name).resolve()
  if not p.is_relative_to(source):raise ValueError('Unsafe admitted input: '+name)
  actual=hashlib.sha256(p.read_bytes()).hexdigest()
  if packet is not None and packet['input_hashes'].get(name)!=actual:
   raise ValueError('Changed/unbound admitted input: '+name)
  return p,actual
 if packet is not None:
  if packet.get('schema')!='worker-fem-admission-v1' or Path(packet['source']).resolve()!=source:
   raise ValueError('Wrong worker FEM source binding')
  for name in packet['input_hashes']:bound(name)
 _,step_hash=bound('assembly.step')
 for name,doc in docs.items():
  p,_=bound(name+'.json')
  if json.loads(p.read_text())!=doc:raise ValueError('Loaded document differs: '+name)
  if packet is None or 'assembly_step_sha256' in doc:
   if doc.get('assembly_step_sha256')!=step_hash:raise ValueError('STEP hash mismatch: '+name)
 return step_hash

def adapt(docs,packet):
 docs=copy.deepcopy(docs);man=docs['design_manifest'];si=docs['structural_interfaces']
 if man['axis']!={'origin_mm':[0,0,0],'direction':[0,0,1]}:raise ValueError('Current FEM geometry adapter requires common world-Z origin')
 models=packet['interpretation']['motor_supports']
 if len(models)!=1:raise ValueError('One resolved supplied motor required')
 model=models[0];rotor,stator=model['rotor'],model['stator'];pair={rotor,stator}
 parts={p['instance_id']:p for p in man['instances']}
 if pair!=set(man['motor']['instances']) or len(pair)!=2:raise ValueError('Resolved motor inventory differs')
 for n,role in ((rotor,'MOTOR_ROTOR'),(stator,'MOTOR_STATOR')):
  if not {role,'MOTOR','SUPPLIED'}<=set(parts[n]['roles']):raise ValueError('Motor exemption lacks supplied identity/role')
 for n,p in parts.items():
  is_motor=bool({'MOTOR_ROTOR','MOTOR_STATOR'}&set(p['roles']))
  if is_motor!=(n in pair):raise ValueError('Unexpected motor stress exemption')
  if n not in pair and p['material'] not in MATERIALS:raise ValueError('Unsupported deformable material '+n)
 original={c['id']:c for c in si['connections']};canonical=packet['connections']
 if len(canonical)!=len(original) or {c['id'] for c in canonical}!=set(original):raise ValueError('Connection coverage differs')
 aliases={a['connection']:a for a in packet['interpretation']['aliases']}
 seen_motor=0
 for c in canonical:
  old=original[c['id']];compare=copy.deepcopy(c);compare['mechanism']=old['mechanism']
  if compare!=old:raise ValueError('Adapter changed connection geometry/declarations')
  if c['mechanism']!=old['mechanism']:
   a=aliases.get(c['id'],{})
   if (a.get('submitted'),a.get('canonical'))!=(old['mechanism'],c['mechanism']):raise ValueError('Unbound mechanism alias')
  if c['mechanism']=='supplied_motor':
   if {c['a'],c['b']}!=pair or c.get('free_dofs')!=['rz']:raise ValueError('Invalid supplied motor joint')
   if abs(c['frame']['axis'][0])+abs(c['frame']['axis'][1])+abs(abs(c['frame']['axis'][2])-1)>1e-7 or abs(c['frame']['origin_mm'][0])+abs(c['frame']['origin_mm'][1])>1e-5:raise ValueError('Unsupported motor joint axis')
   seen_motor+=1
  elif c['mechanism']=='rolling_bearing':
   matches=[b for b in docs['rotational_support']['bearings'] if b['type'] in ('single_row_deep_groove','double_row_angular_contact','four_point_contact') and {b['inner_ring']['instance'],b['outer_ring']['instance']}=={c['a'],c['b']}]
   if len(matches)!=1:raise ValueError('Rolling bearing adapter lacks unique deep-groove pair')
 if seen_motor>1:raise ValueError('Duplicate supplied motor joints')
 si['connections']=copy.deepcopy(canonical)
 insert={i['id']:i for i in si['nominal_inserts']}
 anchors=dict(base=[insert[i]['face'] for i in man['ground_interface']['inserts']],output=man['output_insert_seat_ids'])
 if anchors!=packet['anchors'] or any(len(v)!=4 for v in anchors.values()) or len(set(anchors['base']+anchors['output']))!=8:raise ValueError('Anchor identity/coverage differs')
 if any(f.rsplit(':Face',1)[0]!=man['output_instance_id'] for f in anchors['output']):raise ValueError('Wrong output anchor owner')
 return docs,sorted(pair)


def load_documents(source):
    """Read mandatory canonical documents and an optional extension, unchanged.

    A malformed extension that is present is still rejected. Absence does not
    invent extension facts or require modifying the submitted directory.
    """
    source=Path(source)
    docs={n:json.loads((source/(n+'.json')).read_text()) for n in
          ('design_manifest','structural_interfaces','rotational_support','fit_table')}
    p=source/'contract_extensions.json'
    if p.exists():docs['contract_extensions']=json.loads(p.read_text())
    return docs
