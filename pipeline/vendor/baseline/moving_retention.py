"""Conditional retention within a translated subassembly, not a grasp certificate.

Exactly one moving occurrence is the proposed held body. Its external grasp must
be independently established. Only joints complete BEFORE motion may be used;
final seating/completion cannot retrospectively hold parts during insertion.
"""
from common import finding
from assembly_sequence import vector
from assembly_rigid_groups import select,aggregate


def prepare(operation,step,known):
    ids=operation.get('instances',[]);path=operation.get('translation_path',[])
    if (step.get('path_valid') is not True or not ids or len(set(ids))!=len(ids)
        or not set(ids)<=set(known) or len(path)<2 or not all(vector(v) for v in path)):
        return finding(False,'Continuous known moving-body path is required before retention can be assessed')
    held=operation.get('grasped_instance',ids[0] if len(ids)==1 else None)
    if held not in ids:
        return finding(False,'Identify one moved occurrence as the proposed externally held body',bodies=ids)
    if 'completed_joints_before' not in step:
        return finding(False,'Joint state before motion is unavailable; final completions cannot substitute')
    # First appearance has no previously completed connections. All parts follow
    # a common translation, so local contact/ownership geometry is constant.
    return dict(**finding(True,'Known common-translation path and proposed held body'),
                held_instance=held,poses={i:list(path[0]) for i in ids},
                completed_before=list(step['completed_joints_before']))


def audit(operation,step,parts,materials,rigid,connections,purchased=None):
    from holding_geometry import audit as closure
    prepared=prepare(operation,step,parts)
    if prepared['status']!='PASS':return prepared
    poses=prepared['poses'];held=prepared['held_instance']
    from purchased_units import matching_operation
    unit=matching_operation(operation,step,purchased)
    if unit:
        return dict(**finding(True,'Source-backed non-separable purchased unit with measured spin-invariant occupancy'),
                    purchased_unit=unit,held_instance=held,member_ids=sorted(poses),external_grasp_verified=False,
                    scope='Conditional unit retention only; no rigid ring coupling, external grasp or installation certificate')
    first_appearance=sorted(set(poses)-set(step.get('before',{})))
    if len(poses)>1 and first_appearance:
        return dict(**finding(False,'A multi-body first appearance requires independently verified supplied-unit provenance or earlier individual assembly steps',bodies=first_appearance),
                    external_grasp_verified=False)
    # Excluding stationary owners also prevents a fixed external bearing/retainer
    # from being treated as part of the lifted subassembly.
    selected=select(rigid,connections,prepared['completed_before'],poses)
    shapes={i:parts[i] for i in poses}
    grouped,_,inventory=aggregate(selected,shapes,materials)
    anchor=next(g for g,ids in inventory.items() if held in ids)
    if len(grouped)==1:
        result=finding(True,'All moved bodies belong to the independently verified pre-motion rigid group')
    else:
        result=closure(grouped,{anchor})
    return dict(result,held_instance=held,member_ids=sorted(poses),rigid_groups=inventory,rigid_evidence=selected,
                external_grasp_verified=False,
                scope='Conditional nominal internal retention under common translation, with one proposed body held. External grasp access/attachment, finite loads, collision-free travel and installation remain separate; this result alone cannot award A5.')
