"""First-order frictionless retention through a measured multi-body contact graph.

Grounded IDs are an evaluator-verified boundary, not designer declarations.
Closure is sufficient for nominal rigid holding only; force capacity, actuator
loads, moving-body grasp, fixture attachment and removal are separate obligations.
An unclosed cone means this adapter cannot certify holding, not instability under
a particular gravity/load case.
"""
import numpy as np
from scipy.optimize import linprog
from contact_constraints import contact_row
from common import finding


def analyze(origins, contacts, grounded, scale=1.):
    names=sorted(origins);fixed=set(grounded)
    if not fixed or not fixed<=set(names):
        return finding(False,'Verified fixture grounding is absent or references unknown bodies')
    if len(names)>48:
        return finding(False,'Holding contact network exceeds the bounded 48-body adapter')
    for point in origins.values():
        if np.asarray(point).shape!=(3,) or not np.isfinite(point).all():
            return finding(False,'Holding reference points must be finite measured 3-vectors')
    free=[i for i in names if i not in fixed];indices={i:6*k for k,i in enumerate(free)}
    if not free:
        return finding(False,'No workpiece remains outside the grounded fixture boundary')
    rows=[];edges=set()
    for contact in contacts:
        a,b=contact['a'],contact['b']
        if a not in origins or b not in origins or a==b:
            return finding(False,'Holding contact endpoints must be distinct measured bodies')
        row=np.zeros(6*len(free))
        for owner,sign in [(a,1),(b,-1)]:
            if owner in indices:
                start=indices[owner]
                row[start:start+6]=sign*contact_row(contact['point_mm'],contact['normal'],origins[owner],scale)
        rows.append(row);edges.add(tuple(sorted((a,b))))
    reached=set(fixed)
    while True:
        previous=set(reached)
        for a,b in edges:
            if a in reached or b in reached:reached.update([a,b])
        if previous==reached:break
    disconnected=sorted(set(free)-reached)
    if disconnected:
        return finding(False,'Workpiece has no measured contact path to the verified fixture boundary',bodies=disconnected)
    C=np.asarray(rows).reshape((-1,6*len(free)))
    missing=[];bounds={}
    for body in free:
        bounds[body]={}
        for dof,name in enumerate(['tx','ty','tz','rx','ry','rz']):
            coordinate=indices[body]+dof;maximum=0.
            for sign in [-1,1]:
                obj=np.zeros(C.shape[1]);obj[coordinate]=-sign
                solved=linprog(obj,A_ub=C,b_ub=np.zeros(len(C)),bounds=[(-1,1)]*len(obj),method='highs')
                if not solved.success:return finding(False,'Holding constraint solver did not certify the bounded cone')
                maximum=max(maximum,float(sign*solved.x[coordinate]))
            bounds[body][name]=maximum
            if maximum>1e-7:missing.append({'body':body,'dof':name})
    return dict(**finding(not missing,'Measured contact network closes all workpiece freedoms' if not missing else 'Frictionless form closure is not established; gravity, preload or another holding model may apply'),
                unrestrained=missing,motion_bounds=bounds,grounded_boundary=sorted(fixed),
                scope='Nominal first-order retention only; no fixture strength, active grasp, finite-load or installation/removal certificate')
