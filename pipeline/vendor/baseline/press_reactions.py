"""Measured stationary reaction diagnostics for the conditional press model.

Never grounds a submitted fixture. Endpoint force cases bound their convex
interval only for this unchanged rigid contact network. Tool actuation, receiver
strength, stability and moving-male handling remain independent obligations.
"""
import numpy as np
from common import finding


def operations(certificates, sequence, parts, materials, environment, environment_record,
               fixture_steps=None, fixtures=None, fixture_materials=None):
    import FreeCAD as A
    from load_reactions import audit
    steps={s['operation']:s for s in sequence.get('steps',[])};checks=[]
    fixtures=fixtures or {};fixture_steps=fixture_steps or {};fixture_materials=fixture_materials or {}
    for certificate in certificates.get('operations',[]):
        if certificate.get('status')!='PASS':continue
        oid=certificate['operation'];receiver=certificate['receiver'];male=certificate['male']
        context=dict(operation=oid,receiver=receiver,male=male,interface_id=certificate.get('interface_id'))
        before=dict(steps.get(oid,{}).get('before',{}))
        before.pop(male,None)
        after=dict(steps.get(oid,{}).get('after',{}));after.pop(male,None)
        fixture_before=fixture_steps.get(oid,{}).get('before',{})
        fixture_after=fixture_steps.get(oid,{}).get('after',{})
        if environment_record.get('status')!='PASS' or not environment or receiver not in before or any(p is None for p in before.values()):
            result=finding(False,'Known stationary press receiver state and measured external bench required')
        elif before!=after or any(i not in parts for i in before):
            result=finding(False,'Stationary press reaction model requires unchanged known workpiece poses throughout the operation')
        elif any(i not in fixtures or offset is None or i in parts or i in environment for i,offset in fixture_before.items()):
            result=finding(False,'Present temporary tooling requires distinct measured geometry and known current poses',bodies=sorted(fixture_before))
        elif fixture_before!=fixture_after:
            result=finding(False,'Stationary press reaction model requires unchanged fixture poses throughout the operation',bodies=sorted(set(fixture_before)|set(fixture_after)))
        elif set(fixture_before)-set(fixture_materials):
            result=finding(False,'Present temporary tooling lacks its nominal material model',bodies=sorted(set(fixture_before)-set(fixture_materials)))
        else:
            shapes=dict(environment)
            for identity,offset in before.items():
                shape=parts[identity].copy();shape.translate(A.Vector(*offset));shapes[identity]=shape
            for identity,offset in fixture_before.items():
                shape=fixtures[identity].copy();shape.translate(A.Vector(*offset));shapes[identity]=shape
            axis=np.asarray(certificate['entry_axis'],float)
            point=(np.asarray(certificate['force_line_point_mm'])+np.asarray(before[receiver])).tolist()
            maximum=certificate['force_screen']['force_upper_N'];cases=[]
            for magnitude in [0.,maximum]:
                applied={receiver:[dict(force_N=(-axis*magnitude).tolist(),point_mm=point)]}
                r=audit(shapes,set(environment),dict(materials,**fixture_materials),environment_record['gravity_direction'],applied)
                cases.append(dict(press_force_N=magnitude,**r))
            result=dict(**finding(all(c['status']=='PASS' for c in cases),
                'Stationary contact reactions checked at both endpoints of the nominal press-force interval'),
                load_cases=cases,force_interval_N=[0.,maximum],
                scope='Static reaction existence throughout the convex force interval at the unchanged receiver pose; no force capacity, stability or actuation certificate',
                current_fixtures=sorted(fixture_before),full_holding_certified=False)
        checks.append(dict(context,**result))
    return dict(operations=checks,scope='Conditional stationary press-load reactions only; does not complete A4/A5')
