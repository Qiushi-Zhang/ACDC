"""Bind each required mounting face/seat to evaluator-measured access evidence.

Face declarations identify intended interfaces; actual face type and every local
procedure are independently checked. This is A3 geometric coverage, not external
holding, mount strength, or validation that all design metadata is complete.
"""
from common import finding


def face_type(parts,reference):
    if not isinstance(reference,str) or ':Face' not in reference:return None
    body,index=reference.rsplit(':Face',1)
    if body not in parts or not index.isdigit() or not 1<=int(index)<=len(parts[body].Faces):return None
    face=parts[body].Faces[int(index)-1];kind=type(face.Surface).__name__
    if kind=='Cylinder' and face.Orientation=='Reversed':return 'seat'
    if kind=='Plane':return 'mount'
    return None


def audit(manifest,parts,measurements):
    rows=[];records=measurements.get('operations',[])
    for kind in ['base','output']:
        refs=manifest.get('fixture_face_ids',[]) if kind=='base' else manifest.get('output_insert_seat_ids',[])
        refs=list(refs) if isinstance(refs,list) else []
        if kind=='output':refs.append(manifest.get('output_face_id'))
        issues=[];seats=[];mounts=[]
        for ref in refs:
            category=face_type(parts,ref)
            if category=='seat':seats.append(ref)
            elif category=='mount':mounts.append(ref)
            else:issues.append(dict(**finding(False,'Mounting reference does not identify a supported measured inward cylinder or planar face'),face_reference=ref))
        if len(set(seats))!=len(seats) or len(set(mounts))!=len(mounts):
            issues.append(finding(False,'Required mounting face references must be unique'))
        if not seats or not mounts:
            issues.append(finding(False,'Measured mounting plane and complete intended mounting-seat inventory are required'))
        if kind=='output' and any(ref.rsplit(':Face',1)[0]!=manifest.get('output_instance_id') for ref in seats+mounts):
            issues.append(finding(False,'Output mounting faces must belong to the identified output occurrence'))
        group=[r for r in records if r.get('mounting_kind')==kind]
        # Multiple alternative records need a selected complete procedure rather
        # than accidental cherry-picking of successful seats from different mates.
        names=[r.get('screw') for r in group]
        valid_names=bool(names) and all(isinstance(i,str) and i for i in names) and len(set(names))==len(names)
        same_plate=len({r.get('plate') for r in group if isinstance(r.get('plate'),str)})==1
        if not valid_names or not same_plate:
            issues.append(finding(False,'A complete common-mate procedure with distinct mounting screws is missing'))
        checks=[]
        for ref in seats:
            matches=[r for r in group if r.get('seat_face_reference')==ref]
            if len(matches)!=1:
                checks.append(dict(**finding(False,'This mounting seat lacks one uniquely bound measured access procedure'),interface_id=ref));continue
            row=matches[0]
            bound=((row.get('status')=='FAIL' or row.get('local_mounting_access_certified') is True) and row.get('mount_face_reference') in mounts
                   and valid_names and row.get('group_screw_inventory')==sorted(names)
                   and row.get('other_mounting_screws')==sorted(i for i in names if i!=row.get('screw')))
            checks.append(dict(row,interface_id=ref) if bound else dict(**finding(False,'Mounting procedure lacks the required face binding or complete other-fastener collision context'),interface_id=ref))
        for ref in mounts:
            if not any(r.get('mount_face_reference')==ref and r.get('status')=='PASS' for r in group):
                checks.append(dict(**finding(False,'This mounting face lacks measured contact/access evidence'),interface_id=ref))
        if any(r.get('seat_face_reference') not in seats for r in group):
            issues.append(finding(False,'Mounting procedure contains unbound or unverified additional seats'))
        passed=bool(checks) and not issues and all(r.get('status')=='PASS' for r in checks)
        rows.append(dict(id=kind+' mounting',**finding(passed,'Every intended mounting seat has measured access with the common mate and other screws present' if passed else 'Required mounting-seat access coverage is incomplete',
            any(r.get('finding_code')=='demonstrated_failure' for r in checks)),interfaces=checks,missing_evidence=issues))
    return dict(**finding(all(r['status']=='PASS' for r in rows),'Measured base/output mounting access coverage',
        any(r.get('finding_code')=='demonstrated_failure' for r in rows)),interfaces=rows,scope=__doc__)
