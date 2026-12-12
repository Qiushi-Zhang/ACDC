"""Measured stationary single-body grip under evaluator-derived operation loads.

The body does not move. Entry, closing, opening and withdrawal are checked against
the supplied stationary obstacle state. Initial/final support, another moving
tool, internal joint load transfer and full installation remain separate.
"""
import numpy as np
from common import ROOT,read,finding
from load_reactions import wrench


def audit(target,parts,materials,gravity,grasp,actions):
    from gripper_sequence import handling
    from gripper import geometry,capacity
    if target not in parts or not isinstance(actions,list) or not actions:
        return finding(False,'One actual loaded body and evaluator-derived force/couple records required',instance_id=target)
    operation=dict(id='stationary_load_screen',action='place',instances=[target],
                   translation_path=[[0,0,0],[0,0,0]],grasp=grasp)
    poses={i:[0,0,0] for i in parts}
    # This generated step certifies only the identity transformation. It cannot
    # substitute for validating a submitted body's installation/motion path.
    step=dict(path_valid=True,before=poses,after=poses)
    lifecycle=handling(operation,step,parts,materials,gravity,poses,poses)
    if lifecycle.get('status')!='PASS' or lifecycle.get('handling_grasp_certified') is not True:
        return dict(**finding(False,'Stationary holder contact or tool lifecycle is not established',
                              lifecycle.get('finding_code')=='demonstrated_failure'),
                    instance_id=target,holder_lifecycle=lifecycle,local_stationary_holding_certified=False)
    local=lifecycle['local_grasp'];center=np.asarray(local['center_of_mass_mm'])
    try:
        applied=sum((wrench(row['force_N'],row['point_mm'],center,row.get('moment_Nmm',[0,0,0])) for row in actions),np.zeros(6))
    except (KeyError,ValueError,TypeError) as error:
        return finding(False,'Invalid evaluator operation load: '+str(error),instance_id=target)
    acceleration=read(ROOT/'rules/load_reactions_v2_draft.json')['gravity_m_s2']
    g=np.asarray(gravity,float);g=g/np.linalg.norm(g)
    weight=np.concatenate((g*local['mass_g']*acceleration/1000,np.zeros(3)))
    shapes,measured=geometry(parts[target],{k:grasp[k] for k in ['frame','width_mm']})
    if measured['status']!='PASS':return measured
    properties=read(ROOT/'rules/materials.json')[materials[target]]
    pressure=properties.get('compression_MPa',properties.get('von_mises_MPa'))
    shear=properties.get('shear_MPa',properties.get('von_mises_MPa',0)/np.sqrt(3))
    cases=[]
    for fraction in [0.,1.]:
        load=weight+fraction*applied
        result=capacity(shapes['cells'],center,load,pressure,shear)
        cases.append(dict(operation_load_fraction=fraction,total_wrench_N_Nmm=load.tolist(),**result))
    passed=all(r['status']=='PASS' for r in cases)
    return dict(**finding(passed,'Measured stationary grip and lifecycle support the nominal operation-load interval' if passed else
                          'Measured stationary grip does not certify the factored operation wrench'),
                instance_id=target,local_stationary_holding_certified=passed,installation_holding_certified=False,
                holder_lifecycle=lifecycle,load_cases=cases,applied_wrench_N_Nmm=applied.tolist(),reference_point_mm=center.tolist(),
                load_interval=[0.,1.],scope=__doc__,
                pending=['Initial support and final release retention','Interactions with other moving tools and holders','Any load transfer through other bodies or joints'])
