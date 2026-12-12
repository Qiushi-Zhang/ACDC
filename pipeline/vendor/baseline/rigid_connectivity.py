"""Monotone rigid-group proof with no circular retainer ownership assumptions.

Seed with independently measured full form closure. A screened five-DOF fit
becomes a rigid edge only when opposed axial patches connect its two ALREADY
verified components. A free washer or a cycle of unproven retainers cannot seed
its own proof. This is nominal kinematics, not finite load capacity or assembly.
"""
import numpy as np


def proxy_exemptions(envelopes, manifest):
    meta={p['instance_id']:p for p in manifest.get('instances',[])}
    return sorted({i for e in envelopes.get('bearings',[]) if e.get('status')=='PASS'
                   and e.get('core_proxy_containment_verified') is True
                   for i in e.get('kinematic_proxy_occurrences',[])
                   if 'BEARING' in meta.get(i,{}).get('roles',[])})


def audit(groups, planar, attachments, retention, proxy_occurrences=(), installed_threads=None):
    # The frozen model assigns internal bearing proxies their mean-ring motion;
    # they are not rigidly attached to either ring and cannot seed rigid proofs.
    proxies=set(proxy_occurrences)
    groups={g:[i for i in ids if i not in proxies] for g,ids in groups.items()}
    members = sorted({x for ids in groups.values() for x in ids})
    parent = {x:x for x in members}; proofs=[]
    def root(x):
        while parent[x] != x: x=parent[x]
        return x
    def join(a,b):
        a,b=root(a),root(b)
        if a==b:return False
        parent[max(a,b)]=min(a,b);return True
    for c in (installed_threads or {}).get('connections',[]):
        a,b=c.get('a'),c.get('b')
        if a in parent and b in parent and a!=b and c.get('status')=='PASS' and c.get('witnesses') and set(c.get('locked_dofs',[]))=={'tx','ty','tz','rx','ry','rz'}:
            if join(a,b):proofs.append(dict(a=a,b=b,method='measured_source_backed_nominal_installed_thread',connection_id=c['id'],assumption=c.get('assumption')))
    for c in planar.get('connections',[]):
        a,b=c.get('a'),c.get('b')
        if a not in parent or b not in parent or a==b:continue
        if c.get('status')=='FORM_CLOSED' and set(c.get('locked_dofs',[]))=={'tx','ty','tz','rx','ry','rz'} and c.get('witnesses'):
            if join(a,b):proofs.append(dict(a=a,b=b,method='measured_planar_form_closure',connection_id=c.get('id')))
    partials=[p for p in attachments.get('interfaces',[]) if p.get('status')=='PASS'
              and {'tx','ty','rx','ry','rz'} <= set(p.get('locked_local_dofs',[]))
              and p.get('nominal_contact_area_mm2',0)>0 and p.get('a') in parent and p.get('b') in parent
              and p.get('a')!=p.get('b')]
    valid_fit_ids={p['interface_id'] for p in partials}
    fit_pairs={p['interface_id']:frozenset((p['a'],p['b'])) for p in partials}
    pending=sorted(partials,key=lambda p:p['interface_id']); unresolved=[]
    while pending:
        changed=False; remaining=[]; unresolved=[]
        for p in pending:
            a,b=p['a'],p['b']; ra,rb=root(a),root(b)
            if ra==rb:continue
            axis=np.asarray(p.get('axis',[]),float)
            if axis.shape!=(3,) or not np.isfinite(axis).all() or abs(np.linalg.norm(axis)-1)>1e-7:
                unresolved.append(dict(interface_id=p['interface_id'],reason='Missing measured unit axis'));remaining.append(p);continue
            evidence={-1:[],1:[]}
            for c in retention.get('contacts',[]):
                ca,cb=c.get('a'),c.get('b')
                if c.get('status')!='MEASURED' or ca not in parent or cb not in parent:continue
                if c.get('uncovered_overlap_volume_mm3',float('inf'))>1e-6:continue
                if not set(c.get('requires_screened_fits',[])) <= valid_fit_ids:continue
                if any(fit_pairs[i]!=frozenset((ca,cb)) for i in c.get('requires_screened_fits',[])):continue
                rca,rcb=root(ca),root(cb)
                if (rca,rcb)==(ra,rb):direction=1
                elif (rca,rcb)==(rb,ra):direction=-1
                else:continue
                for patch in c.get('patches',[]):
                    n=np.asarray(patch.get('normal_from_a',[]),float)
                    if patch.get('area_mm2',0)<=1e-6 or n.shape!=(3,) or not np.isfinite(n).all():continue
                    dot=float(n@axis)*direction
                    # Positive area with a fully axial outward normal blocks
                    # one sign of the remaining relative axial translation.
                    if abs(abs(dot)-1)>1e-7:continue
                    sign=1 if dot>0 else -1
                    evidence[sign].append(dict(a=ca,b=cb,faces=patch.get('faces'),area_mm2=patch['area_mm2']))
            if all(evidence.values()):
                proofs.append(dict(a=a,b=b,method='screened_fit_with_connected_bilateral_stops',
                                   interface_id=p['interface_id'],stops={str(k):v for k,v in evidence.items()}))
                join(a,b);changed=True
            else:
                remaining.append(p)
                unresolved.append(dict(interface_id=p['interface_id'],a=a,b=b,
                                       missing_axial_signs=[k for k,v in evidence.items() if not v],
                                       reason='No opposed measured stops between independently connected endpoint components'))
        if not changed:break
        pending=remaining
    # Contacts against multiple ALREADY secured members can jointly immobilize
    # a clamped component. Never pool contacts from disconnected loose retainers.
    if installed_threads is not None:
        from contact_constraints import analyze
        changed=True
        while changed:
            changed=False;bundles={}
            for c in planar.get('connections',[]):
                a,b=c.get('a'),c.get('b')
                if a not in parent or b not in parent or root(a)==root(b):continue
                if c.get('status') not in ['FORM_CLOSED','NOT_FORM_CLOSED']:continue
                ra,rb=root(a),root(b);key=tuple(sorted([ra,rb]));sign=1 if (ra,rb)==key else -1
                for w in c.get('witnesses',[]):
                    bundles.setdefault(key,[]).append(dict(w,normal=(np.asarray(w['normal'])*sign).tolist(),connection_id=c.get('id')))
            for (a,b),witnesses in sorted(bundles.items()):
                if root(a)==root(b) or not witnesses:continue
                points=np.array([w['point_mm'] for w in witnesses]);origin=points.mean(axis=0);scale=max(1.,float(np.ptp(points,axis=0).max()))
                measured=analyze(witnesses,origin,scale)
                if measured['status']=='FORM_CLOSED' and join(a,b):
                    proofs.append(dict(a=a,b=b,method='measured_multibody_unilateral_form_closure',
                                       connection_ids=sorted({w['connection_id'] for w in witnesses}),witnesses=witnesses))
                    changed=True
    rows=[]
    for name,ids in sorted(groups.items()):
        clusters={}
        for x in ids:clusters.setdefault(root(x),[]).append(x)
        rows.append(dict(group_id=name,status='PASS' if ids and len(clusters)==1 else 'NOT_ESTABLISHED',
                         components=[sorted(set(v)) for _,v in sorted(clusters.items())]))
    return dict(method='monotone-measured-rigid-connectivity-v1',groups=rows,proofs=proofs,
                modeled_group_members=groups,exempt_internal_proxies=sorted(proxies),
                unresolved_attachments=unresolved,
                scope='Nominal rigid ownership only; bearing internal constraints, fixed anchoring, finite strength and assembly remain separate checks.')
