"""Verify signed, explicitly declared ring stops on measured CAD constraints.

These diagnostic networks never add restraints to the physical support model.
All ring incident restraints except its fitted seat and named stops are removed;
the other measured bodies retain their constraints, so a loose cap is not a stop.
Internal bearing ties cannot supply independent retention of either ring.
"""
import copy
import numpy as np
from support_network import Network

def isolated_network(net,ring,seat_label,allowed_labels=()):
    out=Network(net.centers);i=net.idx[ring]
    def incident(row):return bool(np.any(np.abs(np.asarray(row)[i:i+6])>1e-14))
    def allowed(label):return any(label.startswith(prefix+':') for prefix in [seat_label,*allowed_labels])
    for row,label in zip(net.eq,net.labels):
        if label.startswith('bearing:'):continue
        if not incident(row) or allowed(label):out.eq.append(row.copy());out.labels.append(label)
    out.ub=[row.copy() for row in net.ub if not incident(row)]
    out.planar_patches=[copy.deepcopy(p) for p in net.planar_patches
        if ring not in {ref.rsplit(':Face',1)[0] for ref in p['faces']}]
    return out

def add_contact(net,shapes,refs):
    from cad_predicates import face,contact_surface_centroid
    a,af=face(shapes,refs[0]);b,bf=face(shapes,refs[1]);patch=af.common(bf)
    if af.distToShape(bf)[0]>1e-5:return dict(valid=False,reason='Declared stop faces have a gap',faces=refs)
    if patch.Area>1e-6:
        kinds=[type(f.Surface).__name__ for f in (af,bf)]
        if kinds==['Plane','Plane']:
            normal=np.asarray(list(af.normalAt(0,0)));other=np.asarray(list(bf.normalAt(0,0)))
            if normal@other>-1+1e-7:return dict(valid=False,reason='Stop face normals are not opposed',faces=refs)
            from planar_patch_oracle import measure
            proof=measure(net,shapes,dict(faces=refs,normal=normal.tolist(),point_mm=list(contact_surface_centroid(patch))))
        elif kinds==['Cone','Cone']:
            from cone_patch_oracle import measure
            proof=measure(net,a,b,af,bf,refs)
        elif kinds==['Cylinder','Cylinder']:
            from cylinder_patch_oracle import measure
            proof=measure(net,a,b,af,bf,refs)
        else:raise ValueError('Declared retention contact requires an unsupported surface adapter: '+str(refs))
        net.planar_patches.append(proof)
        return dict(valid=True,faces=refs,proof=proof)
    return dict(valid=False,faces=refs,common_area_mm2=float(patch.Area),policy='required-finite-area-seat168',reason='Declared axial stop lacks the required finite-area seated face; ordinary edge constraints do not grant this seat credit')

def attachment(net,shapes,docs,instance,owner,axis,point,seat,retention):
    """Independent two-sided axial-stop proof for any fitted attachment.

    The target's own declared fixed joint and all unlisted incident restraints
    are removed. This is also the exact proof used for both bearing rings.
    """
    si=docs['structural_interfaces.json'];connections={c['id']:c for c in si['connections']};results=[]
    for direction,sign in [('positive',1),('negative',-1)]:
        ids=retention[direction];labels=[]
        for cid in ids:
            c=connections[cid]
            if c['mechanism']=='bolted':
                for stack in si['clamp_stacks']:
                    if stack['connection_id']==cid:
                        labels.extend(['clamp:'+stack['id'],'installed_screw:'+stack['screw']])
            elif c['mechanism']=='thread_engagement':
                labels.extend('installed_screw:'+n for n in (c['a'],c['b']))
        diagnostic=isolated_network(net,instance,'seat:'+seat,labels)
        contacts=[];gaps=[]
        for cid in ids:
            c=connections[cid]
            if c['mechanism']!='surface_contact':continue
            for refs in c['mating_faces']:
                if instance in {ref.rsplit(':Face',1)[0] for ref in refs}:
                    try:contacts.append(dict(connection=cid,**add_contact(diagnostic,shapes,refs)))
                    except ValueError as exc:gaps.append(dict(connection=cid,faces=refs,reason=str(exc)))
        witness=None if gaps else diagnostic.motion(diagnostic.row(instance,owner,axis,point),sign)
        verdict=('NO' if any(not p['valid'] for p in contacts) else None if gaps
                 else 'NO' if witness['available'] else 'YES')
        results.append(dict(ring=instance,owner=owner,direction=direction,
            connections=ids,verdict=verdict,contacts=contacts,witness=witness,capability_gaps=gaps,
            rule='Named direct stops plus verified attachments, excluding internal bearing ties and unlisted target contacts',
            finding_scope='Independent signed retention claim'))
    return results

def evaluate(net,shapes,docs,support,measured_bearings):
    results=[]
    for bearing,measured in zip(support['bearings'],measured_bearings):
        for key in ('inner_ring','outer_ring'):
            record=bearing[key]
            rows=attachment(net,shapes,docs,record['instance'],record['owner'],
                measured['axis'],measured['point_mm'],record['seat_connection'],record['retention_connections'])
            results.extend(dict(bearing=bearing['bearing_id'],**r) for r in rows)
    return results
