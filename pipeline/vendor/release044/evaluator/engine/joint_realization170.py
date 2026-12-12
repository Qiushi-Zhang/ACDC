"""Verify physical bindings of explicit ideal joints without inferring a tree.

The published170 nominal fixed-fastening idealization is conditional on complete
existing local clamp/thread checks. It is not preload/torque capacity or a FEM
bond. Ring ownership additionally needs its own measured positive/negative stops.
"""
import numpy as np
from outcomes import answer, unavailable
from operating_kinematics170 import build, from_result

def evaluate(ctx, args):
    docs = ctx['documents']; record = docs['operating_kinematics.json']
    declared = from_result(ctx)
    sh = {b['body']:ctx['shapes'][b['body']] for b in record['bodies']}
    si = docs['structural_interfaces.json']; support = docs['rotational_support.json']
    con = {c['id']:c for c in si['connections']}
    joints = {j['id']:j for j in declared['joints']}
    net, _, _ = build(record, {n:list(s.CenterOfMass) for n,s in sh.items()})
    rows = []; geometries = []; by_bearing = {}; seat_checks = {}; fitted_attachments=[]
    def check(kind, verdict, **kw):
        rows.append(dict(kind=kind, verdict=verdict, **kw))
    def existing(keys):
        results = [ctx['job_results'].get(k, {}) for k in keys]
        if not results or any(r.get('status') != 'DECIDED' for r in results):
            return None, results
        return ('YES' if all(r['verdict']=='YES' for r in results) else 'NO'), results
    from bearing_support import ring_geometry, PhysicalNo
    from cad_predicates import face, measured_seat, cylinder
    from bearing_nominal_network import DOFS
    for b in support['bearings']:
        try:
            g = ring_geometry(sh, b); geometries.append(g)
            by_bearing[frozenset([b[k]['instance'] for k in ('inner_ring','outer_ring')])] = g
            check('bearing_geometry', 'YES', bearing=b['bearing_id'], measurement=g)
        except PhysicalNo as ex:
            check('bearing_geometry', 'NO', bearing=b['bearing_id'], reason=str(ex))
    for c in si['connections']:
        if c['mechanism'] != 'interference_fit': continue
        status, proofs = existing(['fit:'+c['id']+':'+str(i) for i in range(len(c['mating_faces']))])
        measurements = []
        for refs in c['mating_faces']:
            a, af = face(sh, refs[0]); b, bf = face(sh, refs[1])
            m, error = measured_seat(af, bf, 'joint_realization')
            if error:
                status = 'NO' if status=='NO' or error['category']=='ENGINEERING' else None
                measurements.append(error); continue
            measurements.append(m)
            if m['diametral_clearance_mm'] > 1e-5: status = 'NO'
            # A partial cylinder is not a complete radial/tilt certificate.
            import math
            if any(abs(abs(f.ParameterRange[1]-f.ParameterRange[0])-2*math.pi)>1e-7 for f in (af,bf)):
                from split_seat import certificate, SplitSeatGap
                try: certificate(sh, refs, m)
                except SplitSeatGap: status = 'NO' if status=='NO' else None
            if status == 'YES':
                net.joint(a,b,m['axis'],m['axis_point_mm'],['tx','ty','rx','ry','rz'],'seat:'+c['id'])
        # Bind each bearing attachment to its functional bore/outer surface,
        # not merely any cylinder on the same named ring.
        for bearing in support['bearings']:
            for key,radial in (('inner_ring','inner_radius_mm'),('outer_ring','outer_radius_mm')):
                attachment=bearing[key]
                if attachment['seat_connection']!=c['id']:continue
                g=by_bearing.get(frozenset([bearing[k]['instance'] for k in ('inner_ring','outer_ring')]))
                if g is None:
                    status='NO' if status=='NO' else None;continue
                ring=next(x for x in g['rings'] if x['instance']==attachment['instance'])
                refs=[ref for pair in c['mating_faces'] for ref in pair if ref.rsplit(':Face',1)[0]==attachment['instance']]
                if not refs or any(abs(cylinder(face(sh,ref)[1])['radius_mm']-ring[radial])>1e-5 for ref in refs):
                    status='NO'
                    measurements.append(dict(reason='Seat is not on the functional ring surface'))
        seat_checks[c['id']] = (status, measurements)
    screw_records={s['id']:s for s in si['installed_screws']}
    clamp_results = {}
    for stack in si.get('clamp_stacks', []):
        key = stack['screw']
        status, proof = existing(['clamp:'+stack['id'], 'head:'+key, 'thread:'+key, 'receiver:'+screw_records[key]['insert_id']])
        clamp_results[stack['id']] = status
        if status == 'YES':
            point = cylinder(face(sh,stack['thread_faces'][0])[1])['center_mm']
            net.joint(key,stack['receiver'],stack['axis'],point,DOFS,'installed_screw:'+key)
            for n in stack['members'][1:-1]:
                net.joint(n,stack['receiver'],stack['axis'],point,['tz'],'clamp:'+stack['id'])
    ring_owners = {frozenset([b[k]['instance'],b[k]['owner']]):(b,k)
        for b in support['bearings'] for k in ('inner_ring','outer_ring')}
    motors = docs['_nominal_extensions'].get('motor_supports', [])
    def same_axis(j, axis, point):
        a = np.asarray(axis,float);a /= np.linalg.norm(a)
        return (np.linalg.norm(np.cross(a,j['axis_world']))<=1e-7 and
            np.linalg.norm(np.cross(np.asarray(j['point_world_mm'])-point,a))<=1e-5)
    for j in joints.values():
        pair=frozenset([j['parent'],j['child']]); refs=[con[k] for k in j['connections']]
        direct=[c for c in refs if frozenset([c['a'],c['b']])==pair]
        verdict=None; reason='No supported physical realization for the declared joint'; proof={}
        if j['type']=='revolute':
            match=[c for c in direct if c['mechanism']=='rolling_bearing']
            unit=[u for u in motors if frozenset([u['rotor'],u['stator']])==pair]
            if match and pair in by_bearing:
                g=by_bearing[pair];verdict='YES' if same_axis(j,g['axis'],g['point_mm']) and j['limits'] is None else 'NO'
                reason='Two-ring bearing joint must use its measured axis and unrestricted rotation';proof=g
            elif unit and any(c['mechanism']=='supplied_motor' for c in direct):
                u=unit[0]; valid=same_axis(j,u['axis']['direction'],u['axis']['origin_mm']) and j['limits'] is None
                measured=[]
                for n in (u['rotor'],u['stator']):
                    cs=[cylinder(f) for f in sh[n].Faces if type(f.Surface).__name__=='Cylinder']
                    if not cs: valid=False;continue
                    c=max(cs,key=lambda c:c['radius_mm']);measured.append(dict(body=n,**c))
                    valid = valid and same_axis(j,c['axis'],c['center_mm'])
                verdict='YES' if valid else 'NO';reason='Supplied motor axis and unlimited internal rotation';proof=dict(unit=u,cylinders=measured)
            else:
                verdict='NO';reason='Revolute joint must bind an existing ball-bearing ring pair or supplied motor pair'
        elif j['type']=='prismatic':
            seats=[c for c in direct if c['mechanism']=='interference_fit']
            if len(seats)==1:
                verdict, ms=seat_checks[seats[0]['id']];proof=dict(seat=seats[0]['id'],measurements=ms)
                if verdict=='YES' and not all(same_axis(j,m['axis'],m['axis_point_mm']) for m in ms):verdict='NO'
                reason='Measured cylindrical sliding seat; finite travel checked independently against geometry'
            else:verdict='NO';reason='Prismatic joint requires one direct fitted cylindrical-seat connection'
        elif pair in ring_owners:
            b,k=ring_owners[pair];a=b[k]
            needed={a['seat_connection'],*a['retention_connections']['positive'],*a['retention_connections']['negative']}
            verdict=seat_checks.get(a['seat_connection'],(None,[]))[0]
            if not needed<=set(j['connections']):verdict='NO'
            reason='Ring-owner fixed declaration requires its fitted seat and both independent signed stops'
            proof=dict(bearing=b['bearing_id'],ring=a['instance'],required_connections=sorted(needed),signed_stop_check='below')
        else:
            threads=[c for c in direct if c['mechanism']=='thread_engagement']
            stacks=[s for s in si['clamp_stacks'] if s['connection_id'] in j['connections'] and pair<=set(s['members'])]
            if threads:
                screws=[s['id'] for s in si['installed_screws'] if s['id'] in pair]
                verdict,proof=existing([kind+':'+s for s in screws for kind in ('head','thread')]+['receiver:'+screw_records[s]['insert_id'] for s in screws])
                reason='Nominal installed screw-to-receiver fixed joint'
            elif stacks:
                values=[clamp_results[s['id']] for s in stacks]
                verdict='NO' if 'NO' in values else None if None in values else 'YES'
                reason='Explicit170 ideal fixed fastening after complete measured local clamp/head/thread checks; no preload/capacity claim'
                proof=dict(stacks=[s['id'] for s in stacks],results=values)
            else:
                seats=[c for c in direct if c['mechanism']=='interference_fit']
                if len(seats)==1:
                    seat=seats[0];verdict,ms=seat_checks[seat['id']]
                    stops=[c['id'] for c in refs if c['mechanism'] in ('surface_contact','bolted','thread_engagement')]
                    if not stops:verdict='NO'
                    if verdict=='YES':
                        fitted_attachments.append(dict(joint=j['id'],instance=j['child'],owner=j['parent'],
                            axis=ms[0]['axis'],point=ms[0]['axis_point_mm'],seat=seat['id'],
                            retention=dict(positive=stops,negative=stops)))
                    reason='Fixed fitted attachment needs measured no-creep seat and independently checked stops in both directions'
                    proof=dict(seat=seat['id'],stops=stops,signed_stop_check='below')
                else:
                    verdict='NO';reason='Fixed joint lacks a supported fastening or fitted attachment with explicit stops'
        check('joint_realization',verdict,joint=j['id'],reason=reason,proof=proof)
    # Signed retention intentionally strips all incident declared ring joints;
    # they cannot prove their own axial retention. Other locally verified fixed
    # attachments may act as retainers under the explicitly published170 law.
    if len(geometries)==len(support['bearings']) and all(r['verdict']=='YES' for r in rows):
        from retention_claims import evaluate as retention
        try:
            internal={j['id'] for j in joints.values() if j['type']=='revolute' and
                frozenset([j['parent'],j['child']]) in by_bearing}
            keep=[(row,label) for row,label in zip(net.eq,net.labels)
                  if not any(label.startswith('declared_joint170:'+k+':') for k in internal)]
            net.eq=[row for row,label in keep];net.labels=[label for row,label in keep]
            claims=retention(net,sh,docs,support,geometries)
            from retention_claims import attachment
            for fitted in fitted_attachments:
                identity=fitted['joint'];params={k:v for k,v in fitted.items() if k!='joint'}
                claims.extend(dict(joint=identity,**r) for r in attachment(net,sh,docs,**params))
            rows.extend(dict(kind='signed_retention',**q) for q in claims)
        except ValueError as ex:
            check('signed_retention',None,reason=str(ex))
    else:
        check('signed_retention',None,reason='Unrun because complete local realization prerequisites did not pass')
    ev=dict(model='geometry-bound-joint-realization170',checks=rows,
        declared_model=declared['model'],conditional_fixed_fastening=True,
        scope='Nominal attachment/axis/retention evidence; ordinary contacts, assembly and FEM remain separate')
    if any(r['verdict']=='NO' for r in rows):return answer('NO','joint_realization',ev)
    if any(r['verdict'] is None for r in rows):return unavailable('PIPELINE_GAP','joint_realization',ev)
    return answer('YES','joint_realization',ev)
