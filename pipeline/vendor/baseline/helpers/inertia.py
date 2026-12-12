"""Replayable nominal kinetic-energy inertia; mm, g, rad; no CAD edits or FEM."""
import argparse, hashlib, json, math
from pathlib import Path
METHOD='nominal-output-energy-inertia-v1'
DENSITIES={'PLA':.00124,'steel':.00785,'aluminum':.0027,'brass':.0085}
def finite(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x):raise ValueError('Expected finite number')
    return x
def xy(x):
    if len(x)!=2:raise ValueError('XY vector required')
    return [finite(v) for v in x]
def calculate(inventory,mapping):
    parts={p['instance_id']:p for p in inventory['parts']};rows=mapping['occurrences']
    if len(parts)!=len(inventory['parts']) or len(rows)!=len(parts) or {x['instance_id'] for x in rows}!=set(parts):raise ValueError('Exact once-only CAD occurrence coverage required')
    origin=xy(mapping['output_axis_xy_mm']);out=[];total=gears=0.
    for row in rows:
        p=parts[row['instance_id']];category=row['category']
        if category not in ('gear','carrier','shaft','output','hardware','bearing_ring','bearing_internals','fixed','supplied_motor'):raise ValueError('Invalid occurrence category')
        if category in ('fixed','supplied_motor'):
            if not row.get('exclusion_evidence'):raise ValueError('Explain exclusions')
            out.append({'instance_id':row['instance_id'],'category':category,'J_output_kg_m2':0.,'exclusion_evidence':row['exclusion_evidence']});continue
        density=DENSITIES[row['material']];volume=finite(p['volume_mm3'])
        if volume<=0:raise ValueError('Positive solid volume required')
        mass=volume*density;c=xy(p['center_mm'][:2]);tensor=p['inertia_com_mm5']
        if len(tensor)!=3 or any(len(v)!=3 for v in tensor):raise ValueError('3x3 COM tensor required')
        if any(finite(tensor[i][i])<0 for i in range(3)):raise ValueError('Invalid inertia tensor')
        izz=finite(tensor[2][2])*density;alloc=row['allocations']
        if not alloc or abs(sum(finite(a['fraction']) for a in alloc)-1)>1e-9:raise ValueError('Mass fractions must sum to one')
        if category=='bearing_internals':
            if len(alloc)!=2 or any(abs(a['fraction']-.5)>1e-9 for a in alloc):raise ValueError('Bearing internal proxy must split 50/50 between ring motions')
        elif len(alloc)!=1 or alloc[0]['fraction']!=1:raise ValueError('Ordinary body has one full-mass allocation')
        j=0.;details=[]
        for a in alloc:
            f=finite(a['fraction']);s=finite(a['spin_per_output']);o=finite(a['orbit_per_output']);axis=xy(a['axis_xy_mm'])
            if not 0<f<=1 or not a.get('motion_evidence'):raise ValueError('Positive allocation and motion evidence required')
            R=[axis[i]-origin[i] for i in (0,1)];e=[c[i]-axis[i] for i in (0,1)]
            cross=2*o*s*sum(R[i]*e[i] for i in (0,1)) if math.isclose(s,o,rel_tol=0,abs_tol=1e-12) else 0.
            v2=o*o*sum(x*x for x in R)+s*s*sum(x*x for x in e)+cross
            value=f*(izz*s*s+mass*v2)*1e-9
            if value < -1e-15:raise ValueError('Negative kinetic energy')
            value=max(0.,value);j+=value;details.append({'fraction':f,'J_output_kg_m2':value})
        out.append({'instance_id':row['instance_id'],'category':category,'mass_g':mass,'polar_COM_kg_m2':izz*1e-9,'J_output_kg_m2':j,'allocations':details});total+=j
        if category=='gear':gears+=j
    if not any(x['category']=='gear' for x in out) or total<=0:raise ValueError('Positive gear drivetrain inertia required')
    return {'method':METHOD,'status':'PASS','J_output_kg_m2':total,'J_gears_output_kg_m2':gears,'score_contribution':10/(1+total/1e-4),'occurrences':out,'complete_occurrence_coverage':True,'limitations':['Nominal rigid-body inertia; supplied motor and external payload excluded','Bearing internal-envelope mass split equally between ring motions','No friction, efficiency, acceleration or physical tolerance validation']}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    a=argparse.ArgumentParser();a.add_argument('inventory');a.add_argument('mapping');a.add_argument('output');x=a.parse_args()
    v=calculate(json.loads(Path(x.inventory).read_text()),json.loads(Path(x.mapping).read_text()));v.update(inventory_sha256=sha(x.inventory),mapping_sha256=sha(x.mapping));Path(x.output).write_text(json.dumps(v,indent=2)+'\n');print(json.dumps({k:v[k] for k in ('status','J_output_kg_m2','J_gears_output_kg_m2','score_contribution')}))
if __name__=='__main__':main()
