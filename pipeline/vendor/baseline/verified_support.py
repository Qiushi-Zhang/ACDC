"""Bridge measured ownership/interfaces into the six-DOF bearing calculation.

No submitted constraint flags or rank claims are used. Incomplete geometry,
source types, rigid ownership, or grounding produce missing evidence BEFORE a
rank verdict. This adapter currently covers the measured Z-axis ring seats.
"""
from collections import Counter
import numpy as np
from support_network import analyze


def evaluate(rotation, manifest, inventory, measured_support, interfaces, rigid, envelopes):
    groups=rotation.get('rigid_groups',{});parts={p['instance_id']:p for p in inventory.get('parts',[])}
    meta={p['instance_id']:p for p in manifest.get('instances',[])}
    failures=[]; proofs={r['group_id']:r for r in rigid.get('groups',[])}
    def missing(reason,**details):failures.append(dict(reason=reason,**details))
    all_members=[i for ids in groups.values() for i in ids]
    # Use the existing measured core-containment exemption consistently with
    # rigid_connectivity. A bearing label alone is never sufficient.
    from rigid_connectivity import proxy_exemptions
    internal=set(proxy_exemptions(envelopes,manifest))
    rings={b.get(side,{}).get('instance') for b in rotation.get('bearings',[])
           for side in ('inner_ring','outer_ring')}
    internal-=rings
    if not groups or set(all_members)|internal!=set(parts) or set(parts)!=set(meta):
        missing('Rigid-group and CAD/manifest occurrence inventories differ',
                missing_owners=sorted(set(parts)-set(all_members)-internal),
                unknown_members=sorted(set(all_members)-set(parts)),
                cad_without_manifest=sorted(set(parts)-set(meta)),manifest_without_cad=sorted(set(meta)-set(parts)))
    duplicate=[i for i,n in Counter(all_members).items() if n>1]
    if duplicate:missing('Occurrence has multiple rigid owners',instances=sorted(duplicate))
    owner={i:g for g,ids in groups.items() for i in ids}
    unverified=[g for g in groups if proofs.get(g,{}).get('status')!='PASS']
    if unverified:missing('Rigid group couplings are not independently established',groups=sorted(unverified))
    if interfaces.get('status')!='PASS':missing('Bearing interfaces or source-backed types are not complete',missing_certificates=interfaces.get('missing_certificates',[]))
    # Motor mounting is expressly excluded. The supplied case is an ideal anchor;
    # the rotor remains a separate body with one free internal angular DOF.
    cases=[i for i,p in meta.items() if 'MOTOR_FIXED' in p.get('roles',[]) and p.get('material')=='supplied_motor']
    rotors=[i for i,p in meta.items() if 'MOTOR_ROTOR' in p.get('roles',[]) and p.get('material')=='supplied_motor']
    grounded=set();motor=None
    if cases or rotors:
        if len(cases)!=1 or len(rotors)!=1 or owner.get(cases[0])==owner.get(rotors[0]):
            missing('Supplied motor requires distinct uniquely owned case and rotor occurrences')
        else:
            case,rotor=cases[0],rotors[0];grounded.add(owner.get(case))
            # Supplied motor axis is the frozen task datum, not a submitted axis.
            motor=dict(joint_id='supplied_motor_internal',groups=[owner.get(rotor),owner.get(case)],
                       origin_mm=[0.,0.,0.],axis=[0.,0.,1.],supports=[dict(bearing_id='supplied_motor_internal',
                       type='motor_internal',point_mm=[0.,0.,0.],axis=[0.,0.,1.],bilateral_axial_location=True)])
    # External fixed-face boundary condition is declared by the task submission;
    # verify that the referenced actual planar area exists, then ground only its
    # independently rigid owner, never a gear through a nominal connection label.
    anchors=[]
    for ref in manifest.get('fixture_face_ids',[]):
        try:
            identity,index=ref.rsplit(':Face',1);index=int(index)
            if index<1:raise ValueError('Positive face index required')
            face=parts[identity]['faces'][index-1]
            if face['type']=='Plane' and face['area_mm2']>1:
                anchors.append(ref);grounded.add(owner.get(identity))
        except (ValueError,KeyError,TypeError,IndexError):missing('Fixture face reference cannot be measured',face=ref)
    if not grounded or None in grounded:missing('No independently owned fixed boundary is available')
    declarations={b['bearing_id']:b for b in rotation.get('bearings',[])}
    measured={b['bearing_id']:b for j in measured_support.get('joints',[]) for b in j.get('bearings',[])}
    envelope={b['bearing_id']:b for b in envelopes.get('bearings',[])}
    ids=[b['bearing_id'] for b in rotation.get('bearings',[])]
    if len(ids)!=len(set(ids)) or set(measured)!=set(declarations):missing('Measured and submitted bearing inventory differs or contains duplicate IDs')
    paired={}
    for identity,b in declarations.items():
        d=measured.get(identity,{});e=envelope.get(identity,{})
        try:
            inner,outer=b['inner_ring'],b['outer_ring'];a,c=inner['owner_group'],outer['owner_group']
            if a==c or owner[inner['instance']]!=a or owner[outer['instance']]!=c:
                raise ValueError('Ring owners disagree with measured group membership')
            if e.get('status')!='PASS':raise ValueError('Protected bearing region is not verified')
            axis=np.array(e['axis'],float)
            if np.linalg.norm(np.cross(axis,[0,0,1]))>1e-7:raise ValueError('Non-Z seat geometry needs another validated adapter')
            # Use independently measured equal ring midplanes. Mixed widths/offsets
            # require an explicit catalog/geometry adapter, not an average guess.
            rings=d['ring_evidence'];z=[rings[k]['plane_z_mm'] for k in ['inner_ring','outer_ring']]
            if abs(z[0]-z[1])>1e-5:raise ValueError('Unequal ring center planes require a validated bearing-center interpretation')
            xy=rings['inner_ring']['axis_xy_mm'];point=[*xy,z[0]]
            kind=b['type']
            if kind=='double_row_angular_contact':raise ValueError('Double-row spacing needs independently sourced and measured row-spacing evidence')
            # Full verified ring-to-owner rigidity supplies the axial restraint;
            # neither a declared locating flag nor the old direct-stop count does.
            support=dict(bearing_id=identity,type=kind,point_mm=point,axis=[0.,0.,1.],bilateral_axial_location=True)
            key=tuple(sorted((a,c)));paired.setdefault(key,[]).append(support)
        except (ValueError,KeyError,TypeError) as error:missing(str(error),bearing_id=identity)
    joints=[]
    for pair, supports in sorted(paired.items()):
        joints.append(dict(joint_id='bearing_pair:'+':'.join(pair),groups=list(pair),
                           origin_mm=supports[0]['point_mm'],axis=supports[0]['axis'],supports=supports))
    if motor:joints.append(motor)
    required={s[k] for s in manifest.get('stages',[]) for k in ['sun','carrier']} | {p for s in manifest.get('stages',[]) for p in s.get('planets',[])}
    if not required<=set(owner):missing('Required rotating load-bearing occurrences lack owners',instances=sorted(required-set(owner)))
    participating={g for j in joints for g in j['groups']}
    required_groups={owner[i] for i in required if i in owner}
    if required_groups & grounded:missing('Required rotating group is also fixed by the boundary conditions',groups=sorted(required_groups & grounded))
    if required_groups-participating:missing('Required rotating group has no independently measured joint',groups=sorted(required_groups-participating))
    unsupported=set(groups)-grounded-participating
    if unsupported:missing('Body groups lack a measured relative-rotation support or fixed boundary',groups=sorted(unsupported))
    evidence=dict(method='verified-six-dof-bearing-network-v2',internal_bearing_proxies_exempted=sorted(internal-set(all_members)),required_moving_parts=sorted(required),
                  grounded_groups=sorted(g for g in grounded if g is not None),fixture_faces=anchors,
                  joint_specs=joints,missing_evidence=failures,
                  scope='Nominal purchased-bearing support only; assembly, finite strength, running clearance and axial-stack compatibility remain separate checks.')
    if failures:return dict(evidence,status='FAIL',finding_code='missing_evidence',reason='Support calculation withheld because its geometry/ownership assumptions are not established')
    origins={g:np.mean([parts[i]['center_mm'] for i in ids],axis=0).tolist() for g,ids in groups.items()}
    try:network=analyze(origins,grounded,joints)
    except ValueError as error:
        return dict(evidence,status='FAIL',finding_code='missing_evidence',reason='Measured support spec not admissible: '+str(error))
    return dict(evidence,status=network['status'],finding_code='verified_pass' if network['status']=='PASS' else 'demonstrated_failure',
                reason='Measured, independently attached bearing network preserves intended rotation and suppresses unwanted motions' if network['status']=='PASS' else 'Verified ideal support network leaves unwanted motion or suppresses required rotation',network=network)
