"""State-only certificates. A successful trace never means collision-free assembly.

One serial execution order; dependencies express prerequisites. Released relations
are removed BEFORE motion, established relations AFTER motion. No connection can
justify its own prerequisite. Poses are translation offsets from final STEP.
"""
import math
from outcomes import answer,unavailable
EPS=1e-6
def vec(v):
    return isinstance(v,list) and len(v)==3 and all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in v)
def equal(a,b):return math.dist(a,b)<=EPS

def replay(plan,occurrences,connections,initial_certificate=None,operating_kinematics=None):
    from joint_assembly170 import declarations,active_checks,covers_connection
    operating_joints=declarations(operating_kinematics) if operating_kinematics else []
    issues=[];steps=[];physical=set(occurrences);resources=set(plan.get('resources',[]));tracked=physical|resources;ids=[o['id'] for o in plan['operations']]
    def problem(op,reason,**kw):issues.append(dict(operation=op,reason=reason,**kw))
    if len(ids)!=len(set(ids)):problem(None,'Duplicate operation ID')
    states=plan['initial_states']
    if resources&physical or len(resources)!=len(plan.get('resources',[])):problem(None,'Resource/product identity collision')
    if set(states)!=tracked:problem(None,'Initial state coverage differs from product/resource inventory')
    if set(plan['final_requirements']['occurrences'])!=physical:problem(None,'Final requirement must include every physical product occurrence')
    if set(plan['final_requirements']['connections'])!=set(connections):problem(None,'Final requirement must cover every required connection')
    poses={};present=set();seen=set();active=set();done=set();units={}
    for unit in plan['assembly_units']:
        members=set(unit['members'])
        if not members or len(members)!=len(unit['members']) or not members<=physical or any(n in units for n in members):
            problem(None,'Invalid/overlapping unit membership',unit=unit['id'])
        for n in members:units[n]=members
        if unit['kind']=='purchased':
            # Unit identity/procurement is a separate certificate. Never weld rings.
            for c in unit['initial_connections']:
                if c not in connections or not set(connections[c]['members'])<=members or connections[c]['mechanism'] not in ('rolling_bearing','supplied_motor'):
                    problem(None,'Only verified purchased internal relations may start active',connection=c)
                else:active.add(c)
        elif unit['initial_connections']:problem(None,'Custom units cannot start with established connections',unit=unit['id'])
    for n,s in states.items():
        if not vec(s['offset_mm']):problem(None,'Invalid initial offset',instance=n);continue
        poses[n]=s['offset_mm']
        if s['presence']=='present' and n in physical:
            cert=initial_certificate or {}
            if cert.get('verdict')!='YES' or cert.get('predicate')!='initial_layout' or cert.get('evidence',{}).get('initial_states')!=states or n not in cert.get('evidence',{}).get('present',[]):
                return unavailable('PIPELINE_GAP','assembly_state',{'reason':'Initially present product needs verified independent initial-assembly certificate','instance':n})
            seen.add(n)
        if s['presence']=='present':present.add(n)
    if issues:return unavailable('SUBMISSION_ERROR','assembly_state',{'issues':issues})
    for op in plan['operations']:
        key=op['id'];moving=set(op['instances']);path=op['translation_path'];before=set(active)
        present_before=sorted(present);poses_before={n:list(poses[n]) for n in present}
        if not moving<=tracked or len(moving)!=len(op['instances']):problem(key,'Unknown or duplicate moving occurrence')
        if not set(op['depends_on'])<=done:problem(key,'Prerequisite absent, cyclic or out of serial order')
        if not set(op['requires_connections'])<=active:problem(key,'Required connection not active')
        if not set(op['removes_connections'])<=active:problem(key,'Released connection not active')
        if set(op['establishes_connections'])&set(op['removes_connections']):problem(key,'Ambiguous release/establish effect')
        if not set(op['contact_interface_ids'])<=set(connections):problem(key,'Unknown contact binding')
        if op['process_type'] not in ('translate','place','fasten','insert_install','remove','fixture_install','fixture_remove','press_fit','split_ring_install'):
            return unavailable('PIPELINE_GAP','assembly_state',{'reason':'Unimplemented process; legitimate scope extension required','operation':key,'process':op['process_type']})
        active-=set(op['removes_connections'])
        if len(path)<2 or not all(vec(p) for p in path):
            problem(key,'Finite continuous path endpoints required');continue
        if op['process_type'].startswith('fixture_') and not moving<=resources:problem(key,'Fixture operation references product')
        if not op['process_type'].startswith('fixture_') and moving&resources:problem(key,'Product operation references resource')
        removing=op['process_type'] in ('remove','fixture_remove')
        introduced=(moving&physical)-present
        if len(introduced)>1:
            verified=(initial_certificate or {}).get('evidence',{}).get('verified_purchased_units',[])
            intact=[u for u in plan['assembly_units'] if u['id'] in verified and u['kind']=='purchased' and set(u['members'])==introduced]
            if len(intact)!=1:
                return unavailable('PIPELINE_GAP','assembly_state',{'reason':'Simultaneous introduction of an unverified multi-part group needs independent staging/assembly certificate','operation':key,'introduced':sorted(introduced)})
        for n in moving&tracked:
            if not equal(poses[n],path[0]):problem(key,'Teleportation: path start differs from tracked pose',instance=n)
            if n in units and not units[n]<=moving:
                problem(key,'Intact unit must move together',instance=n)
        joint_checks=active_checks(operating_joints,active,moving,path,poses)
        for check in joint_checks:
            if check['verdict']=='NO':problem(key,'Submitted path contradicts an active declared operating joint',joint_check=check)
        changed=any(not equal(path[0],p) for p in path[1:])
        for c in sorted(active):
            members=set(connections[c]['members'])
            if members&moving and (changed or removing) and not members<=moving:
                # This trace cannot validate a relative motion through an active
                # bearing/gear. It is a gap, not a false physical failure.
                if not removing and operating_kinematics and covers_connection(connections[c],operating_joints,active):
                    continue  # Exact active-joint path check above; collision still mandatory.
                if connections[c]['mechanism'] in ('rolling_bearing','gear_mesh','supplied_motor') or connections[c].get('free_dofs'):
                    return unavailable('PIPELINE_GAP','assembly_state',{'reason':'Relative active-joint path needs motion certificate','operation':key,'connection':c})
                problem(key,'Move would break an active relation without explicit release',connection=c)
        if removing:
            if not moving<=present:problem(key,'Removing absent occurrence')
            present-=moving
            for c in active:
                if set(connections[c]['members'])&moving:problem(key,'Removed occurrence leaves active relation',connection=c)
        else:present|=moving;seen|=moving&physical
        for n in moving&tracked:poses[n]=path[-1]
        for c in op['establishes_connections']:
            if c not in connections:problem(key,'Unknown established connection',connection=c);continue
            members=set(connections[c]['members'])
            if not members or not members<=present or not members&moving:
                problem(key,'Establishment needs present endpoints and an acting participant',connection=c);continue
            if any(not equal(poses[n],poses[next(iter(members))]) for n in members):
                problem(key,'Connection endpoints differ from their final relative pose',connection=c);continue
            active.add(c)
        done.add(key);steps.append(dict(operation=key,operating_joint_checks=joint_checks,active_operating_joints=[j['id'] for j in operating_joints if set(j['connections'])<=active],active_before=sorted(before),active_after=sorted(active),present_before=present_before,poses_before=poses_before,present=sorted(present),poses_after={n:list(poses[n]) for n in present}))
    if present!=physical or seen!=physical:problem(None,'Missing final/never-installed occurrences or retained resources',missing=sorted(physical-present),never=sorted(physical-seen),resources_left=sorted(present&resources))
    if any(not equal(poses[n],[0,0,0]) for n in physical):problem(None,'Wrong final poses')
    if active!=set(connections):problem(None,'Missing final connections',missing=sorted(set(connections)-active))
    if issues:return unavailable('SUBMISSION_ERROR','assembly_state',dict(issues=issues,steps=steps))
    return answer('YES','assembly_state',dict(steps=steps,coverage_complete=True,initial_layout=initial_certificate,
        scope='Logical procedure consistency only; connection truth, initial placement, motion collision and tool access remain separate certificates.'))
