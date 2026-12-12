"""Local direct-body holder diagnostics; no implicit joint or fixture grounding."""
from common import finding


def audit(request,parts,materials,environment,environment_record,loads):
    from loaded_grasp import audit as grip
    context=dict(operation=request.get('id'),interface_id=request.get('interface_id'))
    if loads.get('status')!='PASS':
        return dict(**finding(False,'Nominal tightening loads are unavailable for holder assessment'),**context)
    required=loads.get('holding_required_for',[]);proposals=request.get('holding_grasps',[])
    if environment_record.get('status')!='PASS' or not environment:
        return dict(**finding(False,'Measured benchmark workbench and gravity frame required for mounting holder assessment'),**context)
    if not isinstance(proposals,list) or any(not isinstance(r,dict) or not isinstance(r.get('body'),str) for r in proposals):
        return dict(**finding(False,'holding_grasps must identify body and the existing grasp proposal'),**context)
    rows=[]
    for body in required:
        matches=[p for p in proposals if p['body']==body]
        if len(matches)!=1:
            result=finding(False,'One direct holder or a separately verified joint load path is required for this loaded body')
            from contact_transfer import held_pair
            result['measured_contact_alternatives']=[held_pair(body,p['body'],dict(parts,**environment),materials,
                environment_record['gravity_direction'],p.get('grasp'),loads['applied_loads'][body],
                loads['applied_loads'].get(p['body'],[])) for p in proposals if p['body'] in parts and p['body']!=body]
        else:
            result=grip(body,dict(parts,**environment),materials,environment_record['gravity_direction'],
                        matches[0].get('grasp'),loads['applied_loads'][body])
        rows.append(dict(result,instance_id=body))
    unmapped=sorted(set(p['body'] for p in proposals)-set(required))
    # Individual tools are each checked against the stationary CAD inventory;
    # their mutual paths and the advancing driver are NOT certified by this.
    return dict(**finding(False,'Complete mounting holding needs joint load paths, simultaneous tool clearance and support before/after gripping'),
                **context,bodies=rows,unmapped_holder_targets=unmapped,
                all_direct_local_holders_verified=bool(rows) and not unmapped and all(r.get('local_stationary_holding_certified') is True for r in rows),
                installation_holding_certified=False,scope=__doc__)
