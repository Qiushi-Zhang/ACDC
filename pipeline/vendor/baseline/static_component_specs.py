"""Compile the nominal body load ledger into auditable single-part specs.
Supports deliberately suppress local joint compliance, as in the frozen screen.
"""
import numpy as np
from component_fem import face_selector

def interface_selector(part, patch, parts):
    face=next(f for f in parts[part]['faces'] if f['face']==patch['faces'][part])
    selector=face_selector(face)
    if patch['kind']=='cylindrical_seat':
        # pair_frame interval is an absolute axis projection, whereas the FEM
        # selector uses displacement from its supplied origin.
        origin=np.asarray(patch['origin_mm']);axis=np.asarray(patch['axis'])
        selector['cylinder']={'origin':origin.tolist(),'axis':axis.tolist(),'radius_mm':face['Radius'],
                              'tolerance_mm':.08,'axial_range_mm':[0,patch['length_mm']]}
    return selector

def compile_specs(man,inventory,kin,model,flanks):
    parts={p['instance_id']:p for p in inventory['parts']};meta={p['instance_id']:p for p in man['instances']}
    edges={e['id']:e for e in model['connections']}; reactions={i:[] for i in parts}
    for r in model['reactions']:
        e=edges[r['connection_id']]
        for body,sign in [(r['a'],1),(r['b'],-1)]:
            if body is None:continue
            f=np.asarray(r['force_on_a_N'])*sign;m=np.asarray(r['moment_on_a_at_point_Nmm'])*sign;p=np.asarray(r['point_mm'])
            reactions[body].append(dict(connection_id=e['id'],force_N=f.tolist(),moment_Nmm=m.tolist(),moment_center_mm=p.tolist(),
                moment_about_body_Nmm=(m+np.cross(p-parts[body]['center_mm'],f)).tolist(),patches=e.get('evidence',[])))
    planet_ids={p for s in kin['stages'] for p in s['planets']};gear_ids={s[k] for s in kin['stages'] for k in ['sun','ring']}
    cases=[];exclusions=[];missing=[]
    for identity in sorted(i for i,p in meta.items() if p['material']=='PLA'):
        own=reactions[identity]; loads=[];fixed=[];support_ids=[]
        for row in flanks['patches']:
            if row['part_id']!=identity:continue
            if row['status']!='PASS':missing.append(dict(part_id=identity,reason=row['reason']));continue
            selectors=[face_selector(next(f for f in parts[identity]['faces'] if f['face']==n)) for n in row['faces']]
            for selector in selectors:
                if 'cad_face' in selector:selector['compressive_force_N']=row['load']['force_N']
            l=row['load'];loads.append({k:l[k] for k in ['force_N','moment_Nmm','moment_center_mm']}|
                dict(selector={'any_of':selectors,'radial_band':l['radial_band']},evidence={'faces':row['faces'],'role':'gear_flank'}))
        if identity==man['output_instance_id']:
            refs=man.get('output_insert_seat_ids',[])
            for ref in refs:
                owner,n=ref.rsplit(':Face',1)
                if owner!=identity:raise ValueError('Output support belongs to another body')
                matches=[p for r in own for p in r['patches'] if p['faces'].get(identity)==int(n)]
                if not matches:missing.append(dict(part_id=identity,faces=[ref],reason='Output load-exit face has no measured mating connection'));continue
                fixed.append(interface_selector(identity,matches[0],parts))
        elif any(r['connection_id'].startswith('mount:') for r in own):
            for r in own:
                if r['connection_id'].startswith('mount:'):
                    n=int(r['connection_id'].rsplit(':Face',1)[1]);fixed.append(face_selector(parts[identity]['faces'][n-1]));support_ids.append(r['connection_id'])
        else:
            candidates=[r for r in own if r['patches']]
            if identity in planet_ids:
                chosen=[r for r in candidates if any('BEARING' in meta[other].get('roles',[]) for p in r['patches'] for other in p['faces'] if other!=identity)]
            else:
                # Positive axial torque is the upstream transfer for this frozen
                # positive input case; support all such measured interfaces.
                chosen=[r for r in candidates if r['moment_about_body_Nmm'][2]>1e-5]
            for r in chosen:
                support_ids.append(r['connection_id']);fixed.extend(interface_selector(identity,p,parts) for p in r['patches'])
        active=False
        for r in own:
            size=np.linalg.norm(r['force_N'])+np.linalg.norm(r['moment_Nmm'])/10
            active|=size>1e-6
            if r['connection_id'] in support_ids or size<=1e-6:continue
            if not r['patches']:
                missing.append(dict(part_id=identity,interface_id=r['connection_id'],reason='Nonzero rigid-body reaction lacks a finite measured component patch'));continue
            selectors=[interface_selector(identity,p,parts) for p in r['patches']]
            loads.append({k:r[k] for k in ['force_N','moment_Nmm','moment_center_mm']}|
                         dict(selector={'any_of':selectors},evidence={'connection_id':r['connection_id'],'role':'rigid_body_reaction'}))
        if not loads and not active:
            exclusions.append(dict(part_id=identity,reason='Every mapped interface wrench and gear load is zero in the solved nominal static case',
                                   scope='No gravity, installation, preload or retention-capacity loading; RS/AS remain independent'));continue
        if not fixed:
            missing.append(dict(part_id=identity,reason='No measured load-exit support under the documented component-clamping policy',
                                measured_candidate_connections=[r['connection_id'] for r in own if r['patches']],
                                selection_policy='Output seat / external mount / planet bearing; other parts require positive axial torque reaction',
                                reactions=[dict(connection_id=r['connection_id'],force_N=r['force_N'],moment_about_body_Nmm=r['moment_about_body_Nmm']) for r in own],
                                limitation='Unselected existing contacts are not absent geometry; no new clamp or zero-load exemption is inferred'));continue
        if not loads:
            missing.append(dict(part_id=identity,reason='All nonzero transfers were selected as supports; refusing an unloaded FEM pass'));continue
        # Exact duplicate selectors are harmless unions, not extra restraints.
        import json
        unique={json.dumps(s,sort_keys=True):s for s in fixed}
        cases.append(dict(part_id=identity,spec={'fixed_patches':list(unique.values()),'loads':loads},support_connections=support_ids))
    return dict(cases=cases,exclusions=exclusions,missing_evidence=missing,
                scope='Conditional component submodels; local load-exit clamps suppress compliance; no whole assembly contact solve')
