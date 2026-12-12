"""External mounting intent validation; no geometric or engineering verdict."""
from collections import Counter
from tool_access import vector,validate_paths
from screw_tool import working_path


def validate(plan,design_ids,fixture_ids,fit_ids,tool_ids,face_counts=None):
    errors=[]
    def error(index,field,reason):
        errors.append(dict(entry=index,field=field,reason=reason))
    rows=plan.get('external_mounts',[])
    if not isinstance(rows,list):
        return dict(format_valid=False,errors=[dict(entry=None,field='external_mounts',reason='List required')],engineering_verdict=None)
    ordinary={r.get('id') for r in plan.get('operations',[]) if isinstance(r,dict) and isinstance(r.get('id'),str)}
    seen={};interfaces={};screws={};groups={}
    fits=Counter(fit_ids)
    fields=['id','interface_id','fit_id','screw','plate','insert','receiver','tool_id']
    for index,row in enumerate(rows):
        if not isinstance(row,dict):
            error(index,'external_mounts','Each mounting procedure must be an object');continue
        invalid=[k for k in fields if not isinstance(row.get(k),str) or not row[k] or len(row[k])>200]
        for key in invalid:error(index,key,'Nonempty string of at most 200 characters required')
        if invalid:continue
        for key,used in [('id',seen),('interface_id',interfaces),('screw',screws)]:
            if row[key] in used:error(index,key,'Duplicate external mounting '+key)
            used[row[key]]=index
        if row['id'] in ordinary:error(index,'id','ID conflicts with an assembly operation')
        for key,domain in [('receiver',design_ids),('insert',design_ids),('screw',fixture_ids),('plate',fixture_ids),('tool_id',tool_ids)]:
            if row[key] not in domain:error(index,key,'Unknown '+key+' identity')
        if len({row[k] for k in ['receiver','insert','screw','plate']})!=4:
            error(index,'identities','Receiver, insert, screw and plate must be distinct')
        if row['screw'] in design_ids or row['plate'] in design_ids:
            error(index,'identities','External tooling identities must be disjoint from design identities')
        if fits[row['fit_id']]!=1:error(index,'fit_id','Exactly one submitted fit with this ID is required')
        kind=row.get('mounting_kind')
        if kind not in ['base','output']:error(index,'mounting_kind','Expected base or output')
        elif kind in groups and groups[kind]!=row['plate']:error(index,'plate','Each mounting group requires one common mate')
        else:groups[kind]=row['plate']
        face=row.get('receiver_face')
        if not isinstance(face,int) or isinstance(face,bool) or face<1:
            error(index,'receiver_face','Positive one-based CAD face index required')
        elif face_counts is not None and face>face_counts.get(row['receiver'],0):
            error(index,'receiver_face','Face index exceeds measured receiver inventory')
        valid_paths=True
        for key in ['plate_translation_path','screw_translation_path','tool_tip_path','tool_withdrawal_tip_path']:
            path=row.get(key)
            if not isinstance(path,list) or len(path)<2 or not all(vector(p) for p in path):
                error(index,key,'At least two finite 3-vector positions required');valid_paths=False
            elif key.endswith('translation_path') and any(abs(x)>1e-7 for x in path[-1]):
                error(index,key,'Relative path must end at zero final-pose offset')
        if valid_paths:
            result=validate_paths(row['tool_tip_path'],row['tool_withdrawal_tip_path'],row.get('tool_axis'),
                                  working_path(row['tool_tip_path'],row['screw_translation_path']))
            if result['status']!='PASS':error(index,'tool_path',result['reason'])
        holders=row.get('holding_grasps',[])
        if not isinstance(holders,list):
            error(index,'holding_grasps','List of body/grasp proposals required');continue
        targets=set()
        for holder in holders:
            if not isinstance(holder,dict) or not isinstance(holder.get('body'),str):
                error(index,'holding_grasps','Each holder needs a body identity');continue
            target=holder['body'];grasp=holder.get('grasp')
            if target not in design_ids|fixture_ids or target in targets:
                error(index,'holding_grasps','Holder target must be known and unique')
            targets.add(target)
            if not isinstance(grasp,dict) or set(grasp)!={'frame','width_mm','entry_translation_path','withdrawal_translation_path'}:
                error(index,'holding_grasps','Use the existing grasp frame, width and entry/withdrawal paths');continue
            from assembly_environment import frame_matrix
            import math
            try:frame_matrix(grasp['frame'])
            except (ValueError,TypeError):error(index,'holding_grasps','Holder frame must have finite orthogonal unit axes')
            width=grasp['width_mm']
            if isinstance(width,bool) or not isinstance(width,(int,float)) or not math.isfinite(width) or width<=0:
                error(index,'holding_grasps','Finite positive grasp width required')
            for key,endpoint in [('entry_translation_path',-1),('withdrawal_translation_path',0)]:
                path=grasp[key]
                if not isinstance(path,list) or len(path)<2 or not all(vector(p) for p in path):
                    error(index,'holding_grasps','Holder paths require at least two finite translation offsets')
                elif any(abs(v)>1e-7 for v in path[endpoint]):
                    error(index,'holding_grasps','Stationary holder paths must connect at zero body offset')
    return dict(format_valid=not errors,errors=errors,engineering_verdict=None,
                scope='Identity, path and reference consistency only; sourcing, geometry, holding and capacity require independent checks')
