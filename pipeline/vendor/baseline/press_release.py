"""Bounded nominal gravity release of one measured annular press-fit pair.

Actual final engagement determines holding capacity, not the maximum insertion
contact length or its upper force envelope. This is not an operational fixed joint
or a substitute for complete assembly holding and installation coverage.
"""
import math
import numpy as np
from common import ROOT,read,sha,DENSITIES,finding
from tool_access import vector

RULE=ROOT/'rules/press_release_v2_draft.json'


def axial_capacity(mass_g,radius,land,pressure,friction):
    values=[mass_g,radius,land,pressure,friction]
    if any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<=0 for x in values):
        return finding(False,'Finite positive measured mass, final land and nominal pressure/friction required')
    rule=read(RULE);acceleration=read(ROOT/'rules/load_reactions_v2_draft.json')['gravity_m_s2']
    area=2*math.pi*radius*land;capacity=friction*pressure*area
    required=mass_g*acceleration/1000*rule['gravity_load_factor']
    return dict(**finding(required<=capacity,'Nominal final-land friction supports factored axial gravity' if required<=capacity else 'Nominal final-land friction is below the factored axial gravity requirement',required>capacity),
                final_land_mm=land,contact_area_mm2=area,pressure_MPa=pressure,friction_coefficient=friction,
                axial_capacity_N=capacity,required_force_N=required,mass_g=mass_g,load_factor=rule['gravity_load_factor'],
                rule_version=rule['version'],rule_sha256=sha(RULE),excluded=rule['excluded'])


def operations(certificates,sequence,parts,materials,environment,environment_record):
    from assembly import shifted
    from cad import volume_centroid
    from gravity_rest import _measure,audit as direct_rest
    import Part
    steps={s['operation']:s for s in sequence.get('steps',[])};checks=[]
    for cert in certificates.get('operations',[]):
        oid=cert.get('operation');male=cert.get('male');receiver=cert.get('receiver')
        context=dict(operation=oid,male=male,receiver=receiver,interface_id=cert.get('interface_id'))
        after=steps.get(oid,{}).get('after',{});axis=cert.get('entry_axis');point=cert.get('force_line_point_mm')
        values=[cert.get('final_land_mm'),cert.get('maximum_land_mm'),cert.get('male_radius_mm')]
        if cert.get('status')!='PASS' or cert.get('force_screen',{}).get('status')!='PASS':
            result=finding(False,'Independent annular press geometry and material certificate required before release')
        elif (male==receiver or any(i not in parts or i not in after or not vector(after[i]) for i in [male,receiver])
              or math.dist(after[male],after[receiver])>1e-7):
            result=finding(False,'Both measured press members must retain their certified final relative pose')
        elif environment_record.get('status')!='PASS' or not environment:
            result=finding(False,'Measured external benchmark support and gravity frame required for release')
        elif (not vector(axis) or abs(math.hypot(*axis)-1)>1e-7 or not vector(point)
              or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<=0 for x in values)
              or values[0]>values[1]+1e-7):
            result=finding(False,'Measured final engagement, unit axis and force line are incomplete')
        elif any(materials.get(i) not in DENSITIES or len(parts[i].Solids)!=1 or parts[i].Volume<=1e-9 for i in [male,receiver]):
            result=finding(False,'Actual solid geometry and supported material required for both press members')
        else:
            g=environment_record.get('gravity_direction')
            if not vector(g) or math.hypot(*g)<1e-12:
                result=finding(False,'Finite nonzero benchmark gravity required')
            else:
                g=np.asarray(g)/math.hypot(*g);axis=np.asarray(axis);center=np.asarray(list(volume_centroid(parts[male])))
                offset=np.linalg.norm(np.cross(center-np.asarray(point),axis))
                if np.linalg.norm(np.cross(g,axis))>1e-7 or offset>1e-7:
                    result=finding(False,'This release adapter requires centered axial gravity; lateral load or eccentric moment needs a separate certificate',center_axis_offset_mm=float(offset))
                else:
                    masses={i:parts[i].Volume*DENSITIES[materials[i]] for i in [male,receiver]}
                    screen=cert['force_screen']
                    capacity=axial_capacity(masses[male],cert['male_radius_mm'],cert['final_land_mm'],screen.get('pressure_MPa'),screen.get('friction_coefficient'))
                    actual={i:shifted(parts[i],after[i]) for i in [male,receiver]}
                    receiver_rest=direct_rest(actual[receiver],environment,g)
                    centers={i:np.asarray(list(volume_centroid(actual[i]))) for i in actual}
                    combined=sum(masses[i]*centers[i] for i in actual)/sum(masses.values())
                    # Only this load-specific retained configuration is grouped.
                    # Its measured masses include both original solids; intended
                    # elastic overlap is not subtracted and CAD is not repaired.
                    rest=_measure(Part.makeCompound(list(actual.values())),environment,combined.tolist(),g)
                    rest['applicability']='Measured retained press-pair configuration under axial gravity only; not an operational rigid coupling or certificate for other bodies.'
                    passed=capacity['status']=='PASS' and receiver_rest['status']=='PASS' and rest['status']=='PASS'
                    result=dict(**finding(passed,'Nominal axial retention and measured pair rest after tool release' if passed else 'Press-pair release support is not established',capacity['finding_code']=='demonstrated_failure'),
                                capacity=capacity,receiver_support=receiver_rest,release_support=rest,gravity_release_certified=passed,
                                member_masses_g=masses,center_of_mass_mm=combined.tolist(),full_holding_certified=False,
                                scope='Single pair on the benchmark boundary under centered axial gravity. Other workpieces, pickup, actuation, receiver strength, temporary fixtures and full A4/A5 remain independent.')
        checks.append(dict(context,**result))
    return dict(operations=checks,scope='Nominal single-pair gravity release only. No operational rigid joint or complete holding certificate.')
