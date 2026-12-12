"""Sufficient continuous escape certificate, never a retention assumption.

Either the ring or its owner may move. A colliding body can join a candidate
translation only when the enlarged group still satisfies the entire measured
network. Every accepted path is then checked against every remaining obstacle.
An unsuccessful search says nothing about retention or physical failure.
"""
import numpy as np
from bearing_nominal_cad import interval
from sweep import operation
from bearing_nominal_network import basis

def restricted_witnesses(net,ring,owner,axis,point,sign):
    """Search feasible subsets; an infeasible subset never proves retention."""
    dirs=basis(axis);extra=[]
    for n in net.names:
        for d in dirs[:2]:extra.append(net.row(n,None,d,net.centers[n]))
        for d in np.eye(3):extra.append(net.row(n,None,d,net.centers[n],True))
    row=net.row(ring,owner,axis,point)
    for held in (ring,owner):
        w=net.motion(row,sign,extra+[net.row(held,None,axis,net.centers[held])])
        if w['available']:yield w

def certify(sh,net,ring,owner,axis,point,witness,sign):
    axis=np.asarray(axis,float);axis/=np.linalg.norm(axis)
    movers=set();velocity=None
    for n,t in witness['body_twists'].items():
        if np.linalg.norm(t['rotation_per_mm'])>1e-8:return None
        v=np.asarray(t['translation'],float)
        if np.linalg.norm(v)<1e-8:continue
        if min(np.linalg.norm(v-axis),np.linalg.norm(v+axis))>1e-8:return None
        if velocity is None:velocity=axis if v@axis>0 else -axis
        if np.linalg.norm(v-velocity)>1e-8:return None
        movers.add(n)
    if velocity is None:return None
    bounds=[interval(s,axis.tolist()) for s in sh.values()]
    travel=max(x[1] for x in bounds)-min(x[0] for x in bounds)+1
    path=[[0.,0.,0.],(velocity*travel).tolist()]
    history=[]
    while True:
        # Candidate expansion changes no network constraints or geometry.
        vector=np.zeros(net.size)
        for n in movers:
            i=net.idx[n];vector[i:i+3]=velocity
        er=float(max([0.]+[abs(float(row@vector)) for row in net.eq]))
        ur=float(max([0.]+[float(row@vector) for row in net.ub]))
        if net.planar_patches:
            from planar_patch_oracle import extremum
            ur=max(ur,max(extremum(p,vector)[0] for p in net.planar_patches))
        relative=float(net.row(ring,owner,axis,point)@vector)
        if max(er,ur,abs(relative-sign))>1e-7:return None
        certificate=operation(sh,dict(instances=sorted(movers),translation_path=path),{n:[0,0,0] for n in sh})
        history.append(dict(moving=sorted(movers),equality_residual=er,unilateral_residual=ur,
                            relative_axial_speed=relative,certificate=certificate))
        if certificate['verdict']=='YES':
            ri=interval(sh[ring],axis.tolist());oi=interval(sh[owner],axis.tolist())
            rd=float(velocity@axis)*travel if ring in movers else 0.
            od=float(velocity@axis)*travel if owner in movers else 0.
            overlap=min(ri[1]+rd,oi[1]+od)-max(ri[0]+rd,oi[0]+od)
            if overlap>=-1e-5:return None
            return dict(verdict='NO',reason='Ring and owner can separate continuously without collision',
                        method='network-verified-axial-group-escape',moving=sorted(movers),path_mm=path,
                        endpoint_axial_overlap_mm=overlap,certificate=certificate,search_history=history,
                        geometry_changed=False,network_constraints_changed=False)
        # Unknown kernel results are never promoted to a valid candidate.
        if certificate['category']!='ENGINEERING' or certificate['verdict']!='NO':return None
        added={p['obstacle'] for p in certificate['evidence']['pairs'] if p['verdict']=='NO'}-movers
        if not added:return None
        movers.update(added)
        # Strictly growing finite set: at most len(sh) candidates, no heuristic
        # recursion cutoff. Moving both ring and owner fails the row check above.
