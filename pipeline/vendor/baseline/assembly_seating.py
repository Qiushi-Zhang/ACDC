"""Measured installation coverage, currently bounded to a direct annular pair.

Inputs named certificates are evaluator outputs, not submission evidence. This
conjunction proves nominal assembly seating, not operating torque/pullout strength.
Unsupported mechanisms remain individually identified coverage gaps.
"""
from common import finding


def audit(parts, connections, plan, sequence, fits, installation, actuation, reactions, release, holding):
    gaps=[]; checks={}; rows=[]
    def missing(reason, **details):
        gaps.append(dict(**finding(False,reason),**details))
    physical=set(parts)
    if len(physical)!=2 or any(len(s.Solids)!=1 for s in parts.values()):
        missing('Complete seating coverage for this body inventory requires additional measured joint adapters',instances=sorted(physical))
    if len(connections)!=1:
        missing('This bounded seating adapter requires one explicit physical mating relationship; empty or additional relationships are not certified')
    fits_rows=fits.get('interfaces',[])
    if len(fits_rows)!=1:
        missing('Every fit must have unique measured installation coverage; this adapter covers one annular interface')
    if gaps:
        return dict(**finding(False,'Assembly seating coverage is incomplete',fits.get('finding_code')=='demonstrated_failure'),interfaces=gaps,scope=__doc__)
    conn=connections[0];fit=fits_rows[0];joint=conn.get('id');fid=fit.get('interface_id')
    declaration=fit.get('measured',{}).get('submitted',{})
    male=declaration.get('shaft_occurrence');receiver=declaration.get('hole_occurrence')
    context=dict(connection_id=joint,interface_id=fid,male=male,receiver=receiver)
    if (not joint or not fid or male==receiver or {male,receiver}!=physical
        or {conn.get('a'),conn.get('b')}!=physical or conn.get('hardware')
        or conn.get('mechanism')!='interference_fit' or conn.get('fit_ids')!=[fid]):
        missing('Mating endpoints, mechanism and fit references must identify the independently measured annular pair',**context)
    ops=[op for op in plan.get('operations',[]) if joint in op.get('completes_joints',[])]
    if len(ops)!=1:
        missing('One final installation operation must complete this mating relationship',**context)
    else:
        op=ops[0];oid=op.get('id');context['operation']=oid
        steps=[s for s in sequence.get('steps',[]) if s.get('operation')==oid]
        final=sequence.get('steps',[])[-1] if sequence.get('steps') else {}
        if (len(steps)!=1 or steps[0].get('path_valid') is not True
            or joint not in steps[0].get('completed_joints',[]) or joint not in final.get('completed_joints',[])
            or any(final.get('after',{}).get(i)!=[0,0,0] for i in physical)):
            missing('The measured seated pair must remain complete at its final relative pose',**context)
        for name,data,flag in [('installation',installation,None),('actuation',actuation,'direct_press_actuation_certified'),
                               ('reactions',reactions,None),('release',release,'gravity_release_certified')]:
            matches=[r for r in data.get('operations',[]) if all(r.get(k)==context[k] for k in ('operation','interface_id','male','receiver'))]
            if len(matches)!=1:
                checks[name]=finding(False,'Unique matching measured '+name+' certificate is missing')
            else:
                checks[name]=matches[0]
                if flag and matches[0].get(flag) is not True:
                    checks[name]=finding(False,'Measured '+name+' capability is incomplete')
        hr=[r for r in holding.get('operations',[]) if all(r.get(k)==context[k] for k in ('operation','male','receiver'))]
        checks['holding']=hr[0] if len(hr)==1 and hr[0].get('direct_pair_holding_certified') is True else finding(False,'Complete measured direct-pair holding certificate is missing')
    checks['fit']=fit
    checks['fit_inventory']=fits
    passed=not gaps and all(c.get('status')=='PASS' for c in checks.values())
    rows.append(dict(context,**finding(passed,'Measured annular pair installation, final engagement and release' if passed else 'Mating relationship lacks complete measured installation/seating evidence',
        any(c.get('finding_code')=='demonstrated_failure' for c in checks.values())),checks=checks,missing_evidence=gaps))
    return dict(**finding(passed,'All interfaces in the bounded two-body assembly have measured nominal seating' if passed else 'Assembly seating coverage is incomplete',
        any(r.get('finding_code')=='demonstrated_failure' for r in rows)),interfaces=rows,
        complete_bounded_seating_certified=passed,scope=__doc__)
