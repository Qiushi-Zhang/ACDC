"""Conjoin independent measured certificates for a directly supported press pair.

This module consumes evaluator-produced records, never designer certificates.
It does not grant installation, operational joint, or whole-assembly approval.
"""
import math
from common import finding
from tool_access import vector


def audit(op,step,fixture_step,environment,pickup,retention,installation,actuation,reactions,release):
    oid=op['id']
    candidates=[r for r in (installation or {}).get('operations',[]) if r.get('operation')==oid]
    if len(candidates)!=1:
        return finding(False,'One independently measured press interface is required for this holding route')
    cert=candidates[0];male=cert.get('male');receiver=cert.get('receiver')
    keys=['operation','interface_id','male','receiver']
    def matched(data,name):
        rows=[r for r in (data or {}).get('operations',[]) if all(r.get(k)==cert.get(k) for k in keys)]
        return rows[0] if len(rows)==1 else finding(False,'Unique matching measured '+name+' evidence is absent')
    drive=matched(actuation,'actuation');reaction=matched(reactions,'reaction');rest=matched(release,'release')
    axis=cert.get('entry_axis');gravity=environment.get('gravity_direction')
    if (op.get('instances')!=[male] or male==receiver or set(step.get('after',{}))!={male,receiver}
        or set(step.get('before',{}))-{male,receiver} or fixture_step.get('before') or fixture_step.get('after')):
        return finding(False,'This driven holding route requires only the measured press pair and direct benchmark support; additional bodies or fixtures need separate coverage')
    if (not vector(axis) or not vector(gravity) or math.hypot(*gravity)<1e-12
        or math.hypot(*axis)<1e-12
        or math.dist([v/math.hypot(*axis) for v in axis],[-v/math.hypot(*gravity) for v in gravity])>1e-7):
        return finding(False,'Direct bench press holding requires inward force along gravity; other directions need a stability certificate')
    obligations=dict(press_geometry=cert,pickup_support=pickup,moving_retention=retention,
                     press_actuation=drive,press_reactions=reaction,press_release=rest)
    if drive.get('status')=='PASS' and drive.get('direct_press_actuation_certified') is not True:
        obligations['press_actuation']=finding(False,'Direct measured press actuation certificate is incomplete')
    if rest.get('status')=='PASS' and rest.get('gravity_release_certified') is not True:
        obligations['press_release']=finding(False,'Measured final engagement and pair release certificate is incomplete')
    passed=all(r.get('status')=='PASS' for r in obligations.values())
    return dict(**finding(passed,'Measured pickup, direct actuation, stationary reactions and final pair retention' if passed else 'Press holding is not established for every required phase',
                         any(r.get('finding_code')=='demonstrated_failure' for r in obligations.values())),
                checks=obligations,operation=oid,male=male,receiver=receiver,
                direct_pair_holding_certified=passed,
                scope='Centered downward quasistatic press pair directly supported by the benchmark. Stability uses measured pickup, independent receiver rest and combined-pair rest; no other bodies, fixtures or operational coupling are certified.')
