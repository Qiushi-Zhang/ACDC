"""Check the rigid modes of the actual FEM topology before meshing.

The operating bearing query is a separate benchmark obligation. This screen
uses only FEM's published bilateral contacts, flank relations and base/output
anchors. It cannot seat a gap, add a weld, or turn a mechanism into strength NO.
"""
import json,sys
from pathlib import Path
import numpy as np
from fem import rigid,L
from config import TORQUE_NMM
from model_topology import topology,refpatch


def screen(data,shoulders,sign,proposal=None):
    parts=data['parts'];names=sorted(parts);index={n:6*i for i,n in enumerate(names)}
    couplings,anchors,rotor,stator=topology(data,shoulders,sign,proposal)
    rows=[];labels=[]
    for c in couplings:
        pair=c['patches']
        for d in c['directions']:
            row=np.zeros(6*len(names))
            for sense,p in zip((1,-1),pair):
                n=p['body'];part=parts[n];point=np.asarray(c['point_mm'],float)
                if n not in (rotor,stator):
                    if not p['faces']:raise ValueError('Empty deformable contact patch')
                    for number in p['faces']:
                        f=part['faces'][number-1]
                        if f['cad_face']['area_mm2']<=1e-8:raise ValueError('Zero CAD contact area')
                Q=np.eye(6);Q[:3,:]=rigid(point[None,:],part['center_mm'])
                row[index[n]:index[n]+6]+=sense*np.asarray(d)@Q
            rows.append(row);labels.append(c['id'])
    anchored=set()
    for ref in anchors:
        p=refpatch(ref);n=p['body'];f=parts[n]['faces'][p['faces'][0]-1]
        if (n in (rotor,stator) or f['type']!='Cylinder' or
            f.get('Radius',0)<=1e-7 or f['cad_face']['area_mm2']<=1e-8):
            raise ValueError('Anchor is not a positive-area measured cylindrical patch')
        anchored.add(n)
    # Fixing xyz over a positive-area cylinder eliminates all six body modes.
    # These are exactly the existing eight anchor faces, not extra supports.
    for n in sorted(anchored):
        for k in range(6):
            row=np.zeros(6*len(names));row[index[n]+k]=1
            rows.append(row);labels.append('anchor:'+n)
    A=np.asarray(rows,float).reshape((-1,6*len(names)))
    if not np.isfinite(A).all():raise ValueError('Nonfinite rigid screening matrix')
    norms=np.linalg.norm(A,axis=1);A=A[norms>1e-14]/norms[norms>1e-14,None]
    _,s,vh=np.linalg.svd(A,full_matrices=True)
    if any(1e-10<x<1e-7 for x in s):raise ArithmeticError('FEM rigid rank near numerical boundary')
    rank=int(sum(s>1e-8));Z=vh[rank:].T
    residual=float(np.max(np.abs(A@Z))) if Z.size else 0.
    if residual>1e-9:raise ArithmeticError('Rigid-mode witness residual failed')
    F=np.zeros(len(names)*6)
    axis=np.asarray(data['documents']['design_manifest']['axis']['direction'])
    for n,sense in ((rotor,1),(stator,-1)):F[index[n]+3:index[n]+6]=sense*sign*TORQUE_NMM*axis/L
    from quotient import split_modes
    _,_,mode_certificate=split_modes(A,F)
    status='READY' if rank==A.shape[1] else ('READY_WITH_UNLOADED_MODES' if mode_certificate['load_compatible'] else 'UNRESOLVED_RIGID_MODES')
    return dict(schema='fem-rigid-screen-v2',status=status,mode_certificate=mode_certificate,
        physical_strength_verdict=None,sign=sign,bodies=names,anchors=anchors,
        coupling_count=len(couplings),constraint_rank=rank,body_dofs=A.shape[1],
        nullity=Z.shape[1],null_residual=residual,
        load_projection_on_null=float(np.linalg.norm(Z.T@F)),
        moving_bodies=[n for n in names if Z.size and np.linalg.norm(Z[index[n]:index[n]+6])>1e-8],
        normalized_constraint_matrix=A.tolist(),null_basis=Z.tolist(),
        meaning='Readiness for the published seated FEM topology, not a strength or operating-retention verdict')


def run(cad):
    data=json.loads((cad/'extraction.json').read_text());stops=json.loads((cad/'shoulders.json').read_text())
    from general_model import for_experiment
    proposals=json.loads((cad/'model_proposals.json').read_text()) if (cad/'model_proposals.json').exists() else {}
    results=[]
    for sign in (1,-1):
        problem,model,_,_=for_experiment(data,stops,sign,proposals.get(str(sign)))
        (cad/('model_'+str(sign)+'.json')).write_text(json.dumps(model,indent=2,allow_nan=False)+'\n')
        (cad/('model_request_'+str(sign)+'.json')).write_text(json.dumps(__import__('general_model').request(problem),indent=2,allow_nan=False)+'\n')
        results.append(screen(data,stops,sign,proposals.get(str(sign))))
    out=dict(status='READY' if all(r['status'] in ('READY','READY_WITH_UNLOADED_MODES') for r in results) else 'UNRESOLVED_RIGID_MODES',
             physical_strength_verdict=None,cases=results)
    (cad/'rigid_screen.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    return out

if __name__=='__main__':run(Path(sys.argv[1]))
