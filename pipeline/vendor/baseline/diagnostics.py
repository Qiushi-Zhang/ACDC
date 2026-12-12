"""Compact measured findings for hillclimbing; never infer missing verdicts."""
import json
from collections import Counter

def details(run):
    lines=['\nDetailed findings (PASS, demonstrated failure, and missing evidence are distinct):\n']
    def load(name):
        p=run/(name+'.json')
        return json.loads(p.read_text()) if p.exists() else {}
    torque=load('torque_result')
    for case in torque.get('solver',{}).get('cases',[]):
        lines.append(f"- Torque sign {case.get('torque_sign')}: {case.get('status')}; maximum stress/allowable utilization {case.get('max_utilization')} (pass threshold 1).")
    for row in load('manufacturing_result').get('part_results',[]):
        lines.append(f"- Manufacturing {row.get('instance_id')}: {row.get('status')} / {row.get('finding_code')}. {row.get('reason','')} Generated support filament: {row.get('support_extrusion_filament_mm','not recorded')} mm.")
    for filename,label in [('rotational_support_result','Bearing support'),('assembly_result','Assembly')]:
        for key,row in load(filename).get('checks',{}).items():
            lines.append(f"- {label} {key}: {row.get('status')} / {row.get('finding_code','not evaluated')}. {row.get('reason','')}")
    for stage in load('kinematics').get('stages',[]):
        for error in stage.get('errors',[]):lines.append('- Kinematic certificate: '+error)
    return '\n'.join(lines)+'\n'
