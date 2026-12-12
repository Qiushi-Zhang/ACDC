"""Nominal axial compatibility from measured rings and verified ownership.

This bounded adapter uses the existing measured Z-axis seat representation. It
does not infer preload, bearing internal clearance, thermal growth or tolerance
accommodation. Incompatible ideal stack spacing is reported as missing applicable
accommodation evidence, not universal physical impossibility.
"""
import math
from itertools import combinations
from common import finding

TOL=1e-5


def evaluate(rotation,measured,interfaces,network,fits,clearance):
    reasons=[];rows=[];pairs=[]
    def missing(reason,**details):reasons.append(dict(reason=reason,**details))
    for name,result in [('ring interfaces',interfaces),('ring ownership and support network',network),
                        ('fit screens',fits),('positive running gaps',clearance)]:
        if result.get('status')!='PASS':missing('Verified '+name+' are required',upstream_finding=result.get('finding_code'))
    declarations=rotation.get('bearings',[])
    raw=[b for j in measured.get('joints',[]) for b in j.get('bearings',[])]
    ids=[b.get('bearing_id') for b in declarations];mids=[b.get('bearing_id') for b in raw]
    if not ids or len(set(ids))!=len(ids) or len(set(mids))!=len(mids) or set(ids)!=set(mids):
        missing('Measured and declared bearing inventories must match uniquely')
    byid={b.get('bearing_id'):b for b in raw};stacks={}
    for b in declarations:
        identity=b.get('bearing_id');record=byid.get(identity,{});evidence=record.get('ring_evidence',{})
        try:
            if b.get('type')!='single_row_deep_groove':raise ValueError('This axial-stack adapter requires source-verified single-row deep-groove geometry')
            rings=[evidence[side] for side in ['inner_ring','outer_ring']]
            centers=[float(r['plane_z_mm']) for r in rings]
            if not all(math.isfinite(z) for z in centers):raise ValueError('Finite measured ring center planes required')
            for side,r,z in zip(['inner_ring','outer_ring'],rings,centers):
                if r.get('instance')!=b[side]['instance']:raise ValueError('Measured ring identity differs from the submitted unit')
                lo,hi=[float(v[2]) for v in r['bbox_mm']]
                if not all(math.isfinite(v) for v in [lo,hi]) or hi<=lo or abs((lo+hi)/2-z)>1e-7:
                    raise ValueError('Measured ring axial span and center are inconsistent')
            owners=[b[k]['owner_group'] for k in ['inner_ring','outer_ring']]
            if owners[0]==owners[1]:raise ValueError('The two bearing rings cannot share a rigid owner in this revolute model')
            intervals=b.get('axial_center_deviation_mm',{'inner_ring':[0.,0.],'outer_ring':[0.,0.]})
            if not isinstance(intervals,dict) or set(intervals)!={'inner_ring','outer_ring'}:raise ValueError('Axial deviations require both ring intervals')
            for side in ['inner_ring','outer_ring']:
                iv=intervals[side]
                if (not isinstance(iv,list) or len(iv)!=2 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in iv)
                    or not iv[0]<=0<=iv[1]):raise ValueError('Manufactured axial deviations must be finite intervals containing the nominal dimension')
            if b.get('axial_preload_N',0)!=0:missing('Declared preload needs a source-backed force/compliance adapter; nominal alignment cannot establish it',bearing_id=identity)
            inner,outer=centers;di,do=intervals['inner_ring'],intervals['outer_ring']
            mismatch=[outer-inner+do[0]-di[1],outer-inner+do[1]-di[0]]
            ok=max(abs(x) for x in mismatch)<=TOL
            if not ok:missing('Ring center mismatch requires independently established axial accommodation; no preload or internal clearance is assumed',bearing_id=identity,mismatch_interval_mm=mismatch)
            row=dict(bearing_id=identity,owner_groups=owners,inner_center_mm=inner,outer_center_mm=outer,
                     center_mismatch_interval_mm=mismatch,nominal_compatible=ok,
                     manufactured_deviations_mm=intervals,numerical_tolerance_mm=TOL)
            rows.append(row);stacks.setdefault(tuple(sorted(owners)),[]).append(row)
        except (KeyError,TypeError,ValueError,IndexError) as error:missing(str(error),bearing_id=identity)
    for owners,stack in stacks.items():
        for a,b in combinations(stack,2):
            # Normalize ring-side labels to actual common owners; swapped ring
            # ownership must not reverse one measured spacer length silently.
            def coordinates(row):return dict(zip(row['owner_groups'],[row['inner_center_mm'],row['outer_center_mm']]))
            ca,cb=coordinates(a),coordinates(b)
            spacing=[cb[g]-ca[g] for g in owners]
            discrepancy=spacing[1]-spacing[0]
            def mismatch(row):
                interval=row['center_mismatch_interval_mm']
                return interval if row['owner_groups']==list(owners) else [-interval[1],-interval[0]]
            da,db=mismatch(a),mismatch(b)
            difference_interval=[db[0]-da[1],db[1]-da[0]]
            pairs.append(dict(bearings=[a['bearing_id'],b['bearing_id']],owner_groups=list(owners),
                              measured_center_spacings_mm=spacing,spacing_difference_mm=discrepancy,
                              spacing_difference_interval_mm=difference_interval))
            if max(abs(x) for x in difference_interval)>TOL:missing('Rigid owner stacks impose incompatible spacing bounds without an accommodation certificate',bearings=[a['bearing_id'],b['bearing_id']],spacing_difference_interval_mm=difference_interval)
    # Upstream demonstrated defects stay demonstrated. A missing compliance model
    # itself is never promoted to a physical failure of every bearing arrangement.
    demonstrated=any(r.get('finding_code')=='demonstrated_failure' for r in [interfaces,network,fits,clearance])
    return dict(**finding(not reasons,'Measured nominal ring stacks, ownership, fits and running gaps are compatible' if not reasons else 'Axial fit/alignment certificate incomplete; see affected bearing stacks',demonstrated),
                bearings=rows,stack_pairs=pairs,missing_evidence=reasons,
                scope='Nominal measured geometry only unless explicit independent deviation intervals are supplied. No inferred preload, internal bearing clearance or thermal accommodation. Compatible exact nominal double-location is not a manufacturing robustness claim.')
