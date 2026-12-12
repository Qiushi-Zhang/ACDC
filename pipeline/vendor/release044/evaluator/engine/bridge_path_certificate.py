"""Sufficient bridge certificates for complete, continuous deposited paths.

An intermediate G-code vertex is not necessarily an unsupported path endpoint.
Travel, retraction, layer and feature transitions always separate paths. This
module only adds independently measured positive certificates under the existing
10 mm span / 0.22 mm support / 0.4 mm endpoint policy. It does not call an agent,
infer support, or treat a missing certificate as physical print failure.
"""
import math
import re

ARC_CHORD_BOUND_MM = .005
MAX_SPAN_MM = 10.00001
SUPPORT_BUFFER_MM = .22
UNANCHORED_ALLOWANCE_MM = .4


def _arc(start, end, vals, ccw):
    if 'R' in vals or not any(k in vals for k in ('I','J')):
        raise ValueError('Arc requires measured I/J center offsets')
    cx=start[0]+vals.get('I',0);cy=start[1]+vals.get('J',0)
    r=math.hypot(start[0]-cx,start[1]-cy)
    if r<=0: raise ValueError('Degenerate arc')
    r_end=math.hypot(end[0]-cx,end[1]-cy)
    # Rounded G-code endpoints may differ slightly from the nominal circle.
    # Preserve this discrepancy in a conservative positional error bound.
    radial_error=abs(r-r_end)
    aa=math.atan2(start[1]-cy,start[0]-cx);bb=math.atan2(end[1]-cy,end[0]-cx)
    sweep=(bb-aa)%(2*math.pi) if ccw else -((aa-bb)%(2*math.pi))
    if abs(sweep)<1e-10:sweep=2*math.pi if ccw else -2*math.pi
    da=min(.03,2*math.acos(max(-1,1-ARC_CHORD_BOUND_MM/max(r,ARC_CHORD_BOUND_MM))))
    n=max(1,math.ceil(abs(sweep)/da))
    points=[[cx+r*math.cos(aa+sweep*k/n),cy+r*math.sin(aa+sweep*k/n)] for k in range(n+1)]
    points[0]=list(start);points[-1]=list(end)
    exact_length=r*abs(sweep)+radial_error
    chord_length=sum(math.dist(a,b) for a,b in zip(points,points[1:]))
    return points,ARC_CHORD_BOUND_MM+radial_error,max(0,exact_length-chord_length)


def parse_paths(text):
    """Return object layers and bridge paths, preserving deposition order."""
    layers=[];cur=None;active=None;feature=''
    pos=dict(X=0.,Y=0.,Z=0.,E=0.);relative_e=True;relative_xyz=False
    def flush():
        nonlocal active
        if active is not None:
            cur['bridge_paths'].append(active);active=None
    for number,line in enumerate(text.splitlines(),1):
        if line.startswith('; Z_HEIGHT:'):
            flush();cur=dict(z=float(line.split(':')[-1]),has_object=False,bridge_paths=[])
            layers.append(cur)
        if line.startswith('; FEATURE:'):
            next_feature=line.split(':',1)[1].strip()
            if next_feature!=feature:flush()
            feature=next_feature
        cmd=line.split(';',1)[0].strip()
        if not cmd:continue
        op=cmd.split()[0]
        vals={k:float(v) for k,v in re.findall(r'([XYZEIJR])([-+]?(?:\d+(?:\.\d*)?|\.\d+))',cmd)}
        if not all(math.isfinite(v) for v in vals.values()):raise ValueError('Nonfinite G-code')
        if op=='M82':relative_e=False;continue
        if op=='M83':relative_e=True;continue
        if op=='G90':relative_xyz=False;continue
        if op=='G91':relative_xyz=True;continue
        if op=='G92':
            flush();pos.update({k:v for k,v in vals.items() if k in pos});continue
        if op=='G4':flush();continue
        if op not in ('G0','G1','G2','G3'):continue
        new=pos.copy()
        for k in ('X','Y','Z'):
            if k in vals:new[k]=pos[k]+vals[k] if relative_xyz else vals[k]
        extr=vals.get('E',0) if relative_e else vals.get('E',pos['E'])-pos['E']
        if 'E' in vals:new['E']=pos['E']+vals['E'] if relative_e else vals['E']
        moving=any(k in vals for k in ('X','Y','I','J'))
        depositing=extr>0 and moving and op!='G0' and cur is not None
        if depositing and abs(new['Z']-pos['Z'])>1e-9:
            raise ValueError('Nonplanar deposition requires another bridge adapter')
        if depositing:
            if not any(k in feature for k in ('Support','Skirt','Brim','Raft')):cur['has_object']=True
            if 'Bridge' in feature:
                start=[pos['X'],pos['Y']];end=[new['X'],new['Y']]
                if op in ('G2','G3'):
                    points,bound,extra=_arc(start,end,vals,op=='G3')
                else:points=[start,end];bound=extra=0.
                if active is None:
                    active=dict(points=[start],moves=[],position_error_mm=0.,length_error_mm=0.)
                if math.dist(active['points'][-1],start)>1e-9:raise ValueError('Discontinuous deposition path')
                active['points'].extend(points[1:]);active['moves'].append(dict(line=number,op=op,points=points))
                active['position_error_mm']=max(active['position_error_mm'],bound)
                active['length_error_mm']+=extra
            else:flush()
        elif moving or 'E' in vals or ('Z' in vals and new['Z']!=pos['Z']):flush()
        pos=new
    flush()
    # Match the baseline's object-layer indexing, excluding support-only layers.
    return [dict(row,layer=i+1) for i,row in enumerate(x for x in layers if x['has_object'])]


def _lines(geometry):
    if geometry.is_empty:return []
    if geometry.geom_type=='LineString':return [geometry]
    if hasattr(geometry,'geoms'):return [x for g in geometry.geoms for x in _lines(g)]
    return []


def certify_path(path, previous_section):
    from shapely.geometry import LineString, Point
    points=path['points'];error=path['position_error_mm'];extra=path['length_error_mm']
    if not previous_section.is_valid or error>=SUPPORT_BUFFER_MM or error<0 or extra<0:
        return dict(status='UNRESOLVED',reason='Invalid geometry or unbounded arc representation')
    # The eroded support buffer makes a positive certificate conservative for
    # the exact arc, not merely its straight chord approximation.
    support=previous_section.buffer(SUPPORT_BUFFER_MM-error)
    intervals=[];total=0.
    for a,b in zip(points,points[1:]):
        line=LineString([a,b]);length=line.length
        if length<=1e-12:continue
        for fragment in _lines(line.difference(support)):
            lo,hi=sorted([line.project(Point(fragment.coords[0])),line.project(Point(fragment.coords[-1]))])
            if hi-lo>1e-10:intervals.append([total+lo,total+hi])
        total+=length
    intervals.sort();merged=[]
    for lo,hi in intervals:
        if merged and lo<=merged[-1][1]+1e-9:merged[-1][1]=max(hi,merged[-1][1])
        else:merged.append([lo,hi])
    start_supported=support.covers(Point(points[0]));end_supported=support.covers(Point(points[-1]))
    # A curved/backtracking unsupported trace does not become a straight bridge
    # merely because both ends eventually return to support. Preserve such gaps.
    trace=LineString(points)
    arc_ranges=[];move_offset=0.
    for move in path['moves']:
        move_length=sum(math.dist(a,b) for a,b in zip(move['points'],move['points'][1:]))
        if move['op'] in ('G2','G3'):arc_ranges.append((move_offset,move_offset+move_length))
        move_offset+=move_length
    if abs(move_offset-total)>1e-7:raise ValueError('Move/trace length mismatch')
    spans=[]
    for lo,hi in merged:
        length_bound=hi-lo+extra
        anchors=(lo>1e-9 or start_supported) and (hi<total-1e-9 or end_supported)
        first=trace.interpolate(lo);last=trace.interpolate(hi)
        chord=first.distance(last)
        overlaps_arc=any(hi>a+1e-9 and lo<b-1e-9 for a,b in arc_ranges)
        straight=hi-lo-chord<=1e-9*max(1.,hi-lo) and not overlaps_arc
        passed=length_bound<=MAX_SPAN_MM and (length_bound<=UNANCHORED_ALLOWANCE_MM or (anchors and straight))
        spans.append(dict(start_arclength_mm=lo,end_arclength_mm=hi,
            span_upper_bound_mm=length_bound,two_endpoint_anchors=bool(anchors),
            straight_unsupported_trace=bool(straight),certified=bool(passed)))
    return dict(status='CERTIFIED' if all(s['certified'] for s in spans) else 'UNRESOLVED',
        reason='Complete continuous deposited path under existing nominal bridge limits',
        path_length_mm=total,arc_position_error_mm=error,arc_length_error_mm=extra,
        support_buffer_mm=SUPPORT_BUFFER_MM,max_span_mm=MAX_SPAN_MM,
        unanchored_allowance_mm=UNANCHORED_ALLOWANCE_MM,unsupported_intervals=spans,
        first_line=path['moves'][0]['line'],last_line=path['moves'][-1]['line'])
