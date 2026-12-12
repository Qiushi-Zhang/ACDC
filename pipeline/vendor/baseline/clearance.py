"""Conservative all-phase swept-annulus separation plus actual-pose witnesses.
Ambiguous overlapping envelopes cannot earn a friction/smoothness PASS.
"""
import sys,math,itertools
from pathlib import Path
import FreeCAD as A
import Part
from fractions import Fraction
from common import read,write,finding
from cad import radial_upper,box,common_bbox

def run(source,run):
    inv=read(run/'cad/inventory.json');parts={p['instance_id']:p for p in inv['parts']};mapping={p['instance_id']:p for p in read(run/'inertia_map.json')['occurrences']};man=read(source/'design_manifest.json');rs=read(source/'rotational_support.json');shapes={};bounds={}
    intended=set()
    for s in man['stages']:
        for p in s['planets']:
            for g in [s['sun'],s['ring']]:intended.add(frozenset([p,g]))
    for b in rs['bearings']:
        for a,c in itertools.combinations(b['solids'],2):intended.add(frozenset([a,c]))
    def motion(row):
        if row.get('nominal_motion'):
            m=row['nominal_motion'];return [{'fraction':1,'spin_per_output':float(Fraction(m['spin'])),'orbit_per_output':float(Fraction(m['orbit'])),'axis_xy_mm':m['xy']}]
        return row.get('allocations',[])
    def signature(row):
        mm=motion(row)
        if not mm or all(abs(a['spin_per_output'])+abs(a['orbit_per_output'])<1e-12 for a in mm):return ()
        return tuple((a['fraction'],round(a['spin_per_output'],10),round(a['orbit_per_output'],10),tuple(round(x,8)for x in a['axis_xy_mm']))for a in mm)
    def simple_radial_lower(id,xy):
        # Exact tube bound only for entirely coaxial cylinder/plane solids.
        # Otherwise zero is a safe lower bound: overlapping envelopes do NOT
        # prove collision. Avoid repeated expensive OCC whole-solid extrema.
        faces=parts[id]['faces'];cyl=[f for f in faces if f['type']=='Cylinder']
        if cyl and all(f['type']in ['Plane','Cylinder']for f in faces)and all(math.dist(f['Center'][:2],xy)<1e-6 for f in cyl):
            bb=parts[id]['bbox_mm']
            inner=[f['Radius']for f in cyl if f['orientation']=='Reversed'and f['bbox_mm'][0][2]<=bb[0][2]+1e-6 and f['bbox_mm'][1][2]>=bb[1][2]-1e-6]
            if inner:return min(inner)
        return 0.
    def shape(id):
        if id not in shapes:s=Part.Shape();s.read(str(run/'cad/parts'/f'{id}.brep'));shapes[id]=s
        return shapes[id]
    for id,p in parts.items():
        row=mapping[id];alloc=motion(row)
        if not alloc or len(alloc)!=1:bounds[id]=None;continue
        a=alloc[0];xy=a['axis_xy_mm'];s=shape(id);localmax=radial_upper(s,xy)['radius_upper_mm'];R=math.hypot(*xy);z=p['bbox_mm'];localmin=simple_radial_lower(id,xy)
        # Equal spin/orbit is one rigid rotation about output axis; use exact
        # output-axis annulus. Otherwise bound all relative phases conservatively.
        if abs(a['spin_per_output']-a['orbit_per_output'])<1e-9 or R<1e-8:
            maxr=p['envelope']['radius_upper_mm'];minr=simple_radial_lower(id,[0,0])
        else:maxr=R+localmax;minr=max(0,R-localmax,localmin-R)
        bounds[id]=[minr,maxr,z[0][2],z[1][2]]
    result=[]
    for a,b in itertools.combinations(sorted(parts),2):
        ar,br=mapping[a],mapping[b]
        if ar['category']=='bearing_internals'or br['category']=='bearing_internals':continue
        if ar['category']=='supplied_motor'and br['category']=='supplied_motor':continue
        if signature(ar)==signature(br):continue
        if frozenset([a,b])in intended:
            result.append(dict(a=a,b=b,status='EXCLUDED_INTENDED_INTERFACE',reason='Declared nominal gear mesh or ideal bearing internals; not a free-running support clearance'));continue
        pa,pb=parts[a],parts[b];za,zb=pa['bbox_mm'],pb['bbox_mm'];zgap=max(zb[0][2]-za[1][2],za[0][2]-zb[1][2])
        if zgap>1e-5:result.append(dict(a=a,b=b,**finding(True,'Strict axial separation for all rotations',gap_mm=zgap)));continue
        ba,bb=bounds[a],bounds[b]
        if ba is None:
            ba=[simple_radial_lower(a,[0,0]),pa['envelope']['radius_upper_mm'],za[0][2],za[1][2]]
        if bb is None:
            bb=[simple_radial_lower(b,[0,0]),pb['envelope']['radius_upper_mm'],zb[0][2],zb[1][2]]
        gap=max(ba[0]-bb[1],bb[0]-ba[1])
        if gap>1e-5:result.append(dict(a=a,b=b,**finding(True,'Strict swept-annulus radial separation for all phases',gap_mm=gap)));continue
        sa,sb=shape(a),shape(b);witness=None
        if common_bbox(sa,sb):
            for moving,obstacle in [(sa,sb),(sb,sa)]:
                for v in moving.Vertexes[::max(1,len(moving.Vertexes)//16)]:
                    if obstacle.isInside(v.Point,1e-5,False):witness=list(v.Point);break
                if witness:break
        result.append(dict(a=a,b=b,**finding(False,'Actual-pose non-intended interior-point witness'if witness else'Overlapping conservative motion envelopes; strict running clearance not certified',bool(witness)),interior_point_witness_mm=witness))
    failed=[r for r in result if r['status']=='FAIL'];write(run/'clearance_result.json',dict(method='swept-annulus-and-axial-separation-v1',**finding(not failed,'Every pair of different nominal motions classified; unresolved bounds remain explicit',any(r.get('finding_code')=='demonstrated_failure'for r in failed)),pairs=result,checked_pair_count=len(result),unresolved_count=sum(r.get('finding_code')=='missing_evidence'for r in result),limitations=['Swept envelopes are sufficient for PASS but conservative for complex nearby profiles','No coefficient-of-friction or measured running torque prediction','Nominal intended interfaces separated from strict free-running clearance']))
if __name__=='__main__':run(*map(Path,sys.argv[1:3]))
