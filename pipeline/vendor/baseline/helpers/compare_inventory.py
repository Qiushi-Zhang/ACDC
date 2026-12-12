"""Compact native/STEP occurrence and nominal mass-property correspondence."""
import argparse,json,math,hashlib
from pathlib import Path
def compare(a,b):
    aa={x['instance_id']:x for x in a['parts']};bb={x['instance_id']:x for x in b['parts']};issues=[]
    if len(aa)!=len(a['parts']) or len(bb)!=len(b['parts']):issues.append('duplicate IDs')
    for name in sorted(aa.keys()|bb.keys()):
        if name not in aa or name not in bb:issues.append({'id':name,'mismatch':'missing ID; independently establish mapping before comparison'});continue
        for key in ('volume_mm3','center_mm','bbox_mm','inertia_com_mm5'):
            def flatten(v):
                if isinstance(v,list):return [x for w in v for x in flatten(w)]
                return [v]
            av=flatten(aa[name][key]);bv=flatten(bb[name][key])
            if len(av)!=len(bv) or any(not math.isclose(x,y,rel_tol=1e-7,abs_tol=1e-5) for x,y in zip(av,bv)):issues.append({'id':name,'mismatch':key})
    return {'status':'FAIL' if issues else 'PASS','issues':issues,'scope':'IDs and volume/COM/exact bounds/inertia; not proof of identical topology or clearances','source_hashes':[a['source_sha256'],b['source_sha256']]}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('native');p.add_argument('step');p.add_argument('output');a=p.parse_args();r=compare(json.loads(Path(a.native).read_text()),json.loads(Path(a.step).read_text()));Path(a.output).write_text(json.dumps(r,indent=2));print(json.dumps(r))
