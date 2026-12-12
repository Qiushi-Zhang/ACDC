"""Scoped repair: certify each moving member against every stationary obstacle.

An elastic press certificate may replace ONLY its measured male/receiver pair.
It never exempts the rest of a multi-solid bearing or another obstacle. Callers
must independently establish the submitted unit state and loaded-ring process.
"""
import copy,hashlib
import bootstrap
bootstrap.activate()
from assembly import shifted,path_check
from press_installation import operations as legacy_press_operations
from outcomes import answer,unavailable,guarded

def fingerprint(shape):
    return hashlib.sha256(shape.exportBrepToString().encode()).hexdigest()

def measured_press_certificates(plan,sequence,parts,metadata,fit_result):
    operations=[]
    for op in plan['operations']:
        # Expand a moving group into pairwise checks without changing its path,
        # tracked poses, operation ID or geometry. No whole-group waiver.
        for member in op.get('instances',[]):
            singleton=copy.deepcopy(op);singleton['instances']=[member]
            measured=legacy_press_operations({'operations':[singleton]},sequence,parts,metadata,fit_result)
            for row in measured['operations']:
                if row.get('receiver') in op['instances']:continue
                operations.append(dict(row,moving_instances=op['instances'],
                    translation_path=op.get('translation_path'),
                    male_brep_sha256=fingerprint(parts[member]),receiver_brep_sha256=fingerprint(parts[row['receiver']]),
                    receiver_offset=next(s for s in sequence['steps'] if s['operation']==op['id'])['before'].get(row['receiver'])))
    return operations

def verify(parts,operation,before,press_certificates=()):
    ids=operation['instances'];path=operation['translation_path'];checks=[]
    if len(ids)!=len(set(ids)) or not ids or not set(ids)<=set(parts):
        return unavailable('SUBMISSION_ERROR','part_motion',{'reason':'Invalid moving identities'})
    for other,offset in sorted(before.items()):
        if other in ids:continue
        if offset is None:return unavailable('PIPELINE_GAP','part_motion',{'reason':'Unknown obstacle pose','obstacle':other})
        obstacle=shifted(parts[other],offset)
        for member in ids:
            matched=[r for r in press_certificates if r.get('operation')==operation['id'] and r.get('male')==member and r.get('receiver')==other
                     and r.get('status')=='PASS' and r.get('translation_path')==path and r.get('receiver_offset')==offset
                     and r.get('male_brep_sha256')==fingerprint(parts[member]) and r.get('receiver_brep_sha256')==fingerprint(parts[other])
                     and set(r.get('moving_instances',[]))==set(ids)]
            # Certificates are evaluator-generated within the same immutable
            # context, never accepted as designer-provided data.
            result=matched[0] if len(matched)==1 else path_check(parts[member],obstacle,path,max_nodes=64)
            if result.get('status')=='PASS':row=answer('YES','member_path',{'measurement':result})
            elif result.get('finding_code')=='demonstrated_failure':row=answer('NO','member_path',{'measurement':result})
            else:row=unavailable('PIPELINE_GAP','member_path',{'measurement':result,'reason':'Bounded translation/press method could not certify this path'})
            row.update(member=member,obstacle=other,elastic_pair_only=bool(matched));checks.append(row)
    missing=[r for r in checks if r['verdict'] is None]
    failed=[r for r in checks if r['verdict']=='NO']
    if missing:return unavailable('PIPELINE_GAP','part_motion',{'checks':checks,'checked_all_pairs':True,'demonstrated_failures':failed})
    return answer('NO' if failed else 'YES','part_motion',{'checks':checks,'checked_all_pairs':True,
        'scope':'Translation pairs only; internal purchased-unit relationships, loaded ring, actuation, full assembly and tools are separate.'})
