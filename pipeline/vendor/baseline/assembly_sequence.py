"""Pose continuity and joint-completion bookkeeping for assembly certificates.

This is not a collision, holding or attachment certificate. First appearance may
start at a declared staging pose; every later move starts at the tracked pose.
Removing a part does not erase its identity or permit a later teleportation.
Before/after include parked physical occurrences. Active membership is recorded
separately: a parked part remains an obstacle but cannot complete a joint.
Only translation is currently supported; rotations need a separate path adapter.
"""
import math
from collections import Counter
from common import finding


def vector(v):
    return isinstance(v,(list,tuple)) and len(v)==3 and all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in v)

def same(a,b):return math.dist(a,b)<=1e-6


def trace(plan, occurrences, required_joints):
    physical=set(occurrences);poses={};present=set();completed=set();steps=[];issues=[];seen_ops=set();seen_parts=set()
    def issue(op,reason,**details):issues.append(dict(operation=op,reason=reason,**details))
    for op in plan.get('operations',[]):
        identity=op.get('id');action=op.get('action');ids=op.get('instances',[])
        before={i:poses.get(i) for i in sorted(poses)};active_before=sorted(present)
        completed_before=sorted(completed);path_ok=True
        def bad(reason,**details):
            nonlocal path_ok
            path_ok=False;issue(identity,reason,**details)
        if not identity or identity in seen_ops:bad('Assembly operation IDs must be nonempty and unique')
        seen_ops.add(identity)
        if action in ['fixture_install','fixture_remove']:
            # Fixture inventory/poses are managed separately; never pretend these
            # external tools are installed design occurrences.
            steps.append(dict(operation=identity,action=action,before=before,after=dict(before),path_valid=None,
                              active_before=active_before,active_after=sorted(present),parked=sorted(set(poses)-present),
                              completed_joints_before=completed_before,completed_joints=sorted(completed)));continue
        unknown=sorted(set(ids)-physical)
        if not ids or unknown or any(n>1 for n in Counter(ids).values()):bad('Operation must reference unique known design occurrences',unknown_references=unknown)
        moving=set(ids)&physical;path=op.get('translation_path',[])
        if action not in ['place','fasten','insert_install','remove']:
            bad('Operation requires an unsupported rigid-transform/rotation adapter')
            for i in moving:poses[i]=None
        elif not isinstance(path,list) or len(path)<2 or not all(vector(p) for p in path):
            bad('Finite translation path with at least two poses required')
            for i in moving:poses[i]=None
        else:
            for i in moving:
                if i in poses and (poses[i] is None or not same(poses[i],path[0])):
                    bad('Path start does not match the previously recorded occurrence pose',instance_id=i,expected_offset_mm=poses[i],submitted_offset_mm=path[0])
            if action=='remove' and not moving<=present:bad('Cannot remove an occurrence that is not present',instances=sorted(moving-present))
            # A joint is broken by removing an endpoint or changing only some
            # endpoints. Equal common translation preserves a candidate joint;
            # A5 must independently prove the subassembly is actually retained.
            for joint in list(completed):
                endpoints=set(required_joints[joint])
                changes_pose=any(poses.get(i) is None or any(not same(poses[i],v) for v in path) for i in moving if i in poses)
                if endpoints & moving and (action=='remove' or (changes_pose and not endpoints<=moving)):
                    completed.remove(joint)
            for i in moving:poses[i]=list(path[-1])
            seen_parts.update(moving)
            if action=='remove':present-=moving
            else:present|=moving
        for joint in op.get('completes_joints',[]):
            if joint not in required_joints:issue(identity,'Unknown joint-completion reference',joint_id=joint);continue
            endpoints=set(required_joints[joint])
            if not endpoints<=present or any(poses.get(i) is None for i in endpoints):
                issue(identity,'Joint completion references absent or unknown-pose endpoints',joint_id=joint);continue
            if not endpoints & moving or not path_ok:
                issue(identity,'Joint completion needs a valid operation on one of its endpoints',joint_id=joint);continue
            offsets=[poses[i] for i in endpoints]
            if not offsets or any(not same(offsets[0],v) for v in offsets[1:]):
                issue(identity,'Joint endpoints do not share the submitted relative final geometry',joint_id=joint);continue
            completed.add(joint)
        steps.append(dict(operation=identity,action=action,instances=sorted(moving),before=before,
                          after={i:poses.get(i) for i in sorted(poses)},path_valid=path_ok,
                          active_before=active_before,active_after=sorted(present),parked=sorted(set(poses)-present),
                          completed_joints_before=completed_before,completed_joints=sorted(completed)))
    missing=sorted(physical-present);never=sorted(physical-seen_parts)
    wrong_pose=sorted(i for i in present if poses.get(i) is None or not same(poses[i],[0,0,0]))
    missing_joints=sorted(set(required_joints)-completed)
    for joint,endpoints in required_joints.items():
        if not endpoints or not set(endpoints)<=physical:issue(None,'Required joint has unknown physical endpoints',joint_id=joint)
    ok=not (issues or missing or never or wrong_pose or missing_joints)
    return dict(method='continuous-translation-assembly-sequence-v1',
                **finding(ok,'All design occurrences, continuous poses and required joint-completion operations accounted for' if ok else 'Assembly sequence has incomplete occurrence, pose or joint-completion evidence'),
                missing_evidence=issues,missing=missing,never_installed=never,wrong_final_pose=wrong_pose,
                incomplete_joints=missing_joints,steps=steps,
                scope='Completeness bookkeeping only. Joint-completion statements require independent A2-A5 geometry, seating, tool and holding verification.')


def required_connections(manifest, structural=None):
    connections=structural.get('connections',[]) if structural is not None else manifest.get('edges',[])
    physical={p['instance_id'] for p in manifest.get('instances',[])}
    result={}
    for c in connections:
        # A named external boundary is not a physical design component to install.
        if c.get('type','').upper()=='FIXTURE' and not {c.get('a'),c.get('b')}<=physical:continue
        key=c.get('id')
        if not key or key in result:raise ValueError('Required connection IDs must be nonempty and unique')
        result[key]=[c.get('a'),c.get('b')]+list(c.get('hardware',[]))
    return result
