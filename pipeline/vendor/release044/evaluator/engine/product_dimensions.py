"""Independent exact-CAD product dimensions; no native metadata dependency."""
import math

def measure(ctx):
    from cad import box,radial_upper
    ids=sorted(r['instance_id'] for r in ctx['documents']['design_manifest.json']['instances'])
    rows=[dict(instance_id=n,bbox_mm=box(ctx['shapes'][n]),radial_bounds=radial_upper(ctx['shapes'][n],[0,0])) for n in ids]
    return dict(model='step-product-dimensions-v1',source_sha256=ctx['compiled']['input_hashes']['assembly.step'],parts=rows)

def verified(proof,ctx):
    if not isinstance(proof,dict) or proof.get('model')!='step-product-dimensions-v1':return False
    if proof.get('source_sha256')!=ctx['compiled']['input_hashes']['assembly.step']:return False
    ids=[r['instance_id'] for r in ctx['documents']['design_manifest.json']['instances']]
    rows=proof.get('parts',[])
    if len(rows)!=len(ids) or sorted(p.get('instance_id','') for p in rows)!=sorted(ids):return False
    try:
        for p in rows:
            lo,hi=p['bbox_mm'];rb=p['radial_bounds']
            if len(lo)!=3 or len(hi)!=3 or not all(math.isfinite(v) for v in lo+hi+[rb['radius_lower_mm'],rb['radius_upper_mm']]):return False
            if any(a>b for a,b in zip(lo,hi)) or not 0<=rb['radius_lower_mm']<=rb['radius_upper_mm']:return False
    except (KeyError,ValueError,TypeError):return False
    return True
