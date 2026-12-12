"""Continuous planar rigid-rotation clearance. Positive lower bounds cover all phases.
This certifies ONLY supplied profiles/kinematics; evaluator must establish CAD
section/extrusion correspondence. Intended tooth contact is a separate condition.
No physical friction, compliant contact, or sparse-sampling PASS is inferred.
"""
import argparse,hashlib,json,math,time
from fractions import Fraction
from functools import reduce
from pathlib import Path
from shapely.geometry import Polygon
from shapely.affinity import rotate

def certify(spec):
    started=time.monotonic();kind=spec['kind']
    if kind not in ('separate','contained'):raise ValueError('kind must be separate or contained (b inside a)')
    bodies=[spec['a'],spec['b']];polys=[Polygon(x['points']) for x in bodies]
    if any(not p.is_valid or p.is_empty or p.area<=0 for p in polys):raise ValueError('Valid nonzero closed polygons required')
    rates=[Fraction(str(x['rate'])).limit_denominator(1000000) for x in bodies]
    if any(abs(float(q)-float(Fraction(str(x['rate']))))>1e-12 for q,x in zip(rates,bodies)):raise ValueError('Use exact rational rotation rates as strings')
    # Common full period such that both bodies rotate whole revolutions.
    den=math.lcm(*(x.denominator for x in rates));nums=[abs(int(q*den)) for q in rates];g=math.gcd(*nums);period=2*math.pi*den/g if g else 0.
    centers=[x['center_xy_mm'] for x in bodies];errors=[float(x['profile_error_mm']) for x in bodies]
    if any(not math.isfinite(e) or e<0 for e in errors):raise ValueError('Nonnegative certified profile errors required')
    lips=sum(abs(float(q))*max(math.dist(p,c) for p in poly.exterior.coords) for q,poly,c in zip(rates,polys,centers))
    err=sum(errors);calls=0;cells=[];queue=[(0.,period)] if period else [(0.,0.)];minimum=float('inf');maxcells=int(spec.get('max_evaluations',30000))
    if not 1<=maxcells<=30000:raise ValueError('Evaluation cap 1..30000')
    while queue:
        lo,hi=queue.pop();mid=(lo+hi)/2;aa,bb=[rotate(p,float(q)*mid,origin=c,use_radians=True) for p,q,c in zip(polys,rates,centers)];calls+=1
        if kind=='separate':
            gap=aa.distance(bb);intrusion=aa.buffer(-errors[0],join_style=2).intersection(bb.buffer(-errors[1],join_style=2)).area
        else:
            gap=aa.boundary.distance(bb) if aa.covers(bb) else 0.;intrusion=bb.buffer(-errors[1],join_style=2).difference(aa.buffer(errors[0],join_style=2)).area
        if intrusion>1e-8:
            return {'status':'FAIL','finding_code':'demonstrated_failure','reason':'Profile interference witness exceeds declared approximation error','witness_phase_rad':mid,'robust_intersection_area_mm2':intrusion,'evaluations':calls}
        lower=gap-lips*(hi-lo)/2-err
        if lower>1e-5:
            cells.append([lo,hi,lower]);minimum=min(minimum,lower);continue
        if calls>=maxcells or hi-lo<1e-9:
            return {'status':'FAIL','finding_code':'benchmark_rejection','reason':'No strict separation certificate at contact or within finite interval resolution; not evidence of interference. Use contact-specific evidence for intended tooth contact.','evaluations':calls,'sampled_gap_mm':gap}
        queue.extend([(mid,hi),(lo,mid)])
    return {'status':'PASS','finding_code':'verified_pass','reason':'Positive separation bound covers full common rotation period','period_rad':period,'minimum_certified_gap_mm':minimum,'lipschitz_mm_per_rad':lips,'profile_error_mm':err,'intervals':cells,'evaluations':calls,'elapsed_seconds':time.monotonic()-started}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('spec');p.add_argument('output');a=p.parse_args();result=certify(json.loads(Path(a.spec).read_text()));result['spec_sha256']=hashlib.sha256(Path(a.spec).read_bytes()).hexdigest();Path(a.output).write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='intervals'}))
