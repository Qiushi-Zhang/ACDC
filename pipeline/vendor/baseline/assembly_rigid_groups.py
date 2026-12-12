"""Filter evaluator-measured rigid proofs by actual completed assembly state.

Never use a submitted rigid-group name as a proof. Dependencies must still be
connected in the current state; absent/moved/unfinished retainers invalidate them.
"""
import math
from assembly_sequence import vector

def select(rigid,connections,completed,poses):
    parent={i:i for i in poses};used=[];withheld=[];done=set(completed)
    def root(i):
        while parent[i]!=i:i=parent[i]
        return i
    def join(a,b):
        ra,rb=root(a),root(b)
        if ra!=rb:parent[max(ra,rb)]=min(ra,rb)
    for proof in rigid.get('proofs',[]):
        a,b=proof.get('a'),proof.get('b');reason=None;matched=[]
        method=proof.get('method')
        if method=='measured_planar_form_closure':
            matched=[c for c in connections if c.get('id')==proof.get('connection_id') and {c.get('a'),c.get('b')}=={a,b}]
        elif method=='screened_fit_with_connected_bilateral_stops':
            matched=[c for c in connections if proof.get('interface_id') in c.get('fit_ids',[]) and {c.get('a'),c.get('b')}=={a,b}]
        else:reason='Unsupported proof mechanism'
        if not reason and (len(matched)!=1 or matched[0].get('id') not in done):reason='Unique corresponding joint has not been completed'
        endpoints={a,b}
        if len(matched)==1:endpoints.update(matched[0].get('hardware',[]))
        for patches in proof.get('stops',{}).values():
            for patch in patches:endpoints.update([patch.get('a'),patch.get('b')])
        if not reason and (not endpoints<=set(poses) or not all(vector(poses[i]) for i in endpoints)):
            reason='Rigid proof endpoints/retainers are absent or have unknown poses'
        if not reason and any(math.dist(poses[a],poses[i])>1e-6 for i in endpoints):
            reason='Rigid proof geometry is not in its measured relative pose'
        if not reason and method=='screened_fit_with_connected_bilateral_stops':
            for sign in ['-1','1']:
                candidates=proof.get('stops',{}).get(sign,[])
                if not any({root(p['a']),root(p['b'])}=={root(a),root(b)} for p in candidates):
                    reason='Axial stop ownership is not independently connected in this assembly state';break
        if reason:withheld.append(dict(a=a,b=b,method=method,reason=reason));continue
        join(a,b);used.append(dict(proof,joint_id=matched[0]['id']))
    clusters={}
    for i in sorted(parent):clusters.setdefault(root(i),[]).append(i)
    return dict(groups=list(clusters.values()),used_proofs=used,withheld_proofs=withheld,
                scope='Nominal current-state retention only; installation feasibility and finite strength remain separate')


def aggregate(selection,shapes,materials):
    import Part,hashlib,json
    result={};masses={};inventory={};seen=set()
    for group in selection['groups']:
        if not group or seen&set(group) or not set(group)<=set(shapes):raise ValueError('Invalid independently verified rigid partition')
        seen.update(group)
        identity=group[0] if len(group)==1 else '__rigid_'+hashlib.sha256(json.dumps(sorted(group)).encode()).hexdigest()
        if identity in result or (len(group)>1 and identity in shapes):raise ValueError('Rigid group identity collision')
        members={i:shapes[i] for i in group}
        result[identity]=shapes[group[0]] if len(group)==1 else Part.makeCompound(list(members.values()))
        masses[identity]={'members':members,'materials':{i:materials.get(i) for i in group}}
        inventory[identity]=list(group)
    if seen!=set(shapes):raise ValueError('Rigid partition omits measured occurrences')
    return result,masses,inventory
