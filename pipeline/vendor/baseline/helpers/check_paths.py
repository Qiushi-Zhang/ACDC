"""Conservative straight-translation certificates, executed by the evaluator.

FreeCAD Python: AppRun python /checks/check_paths.py ASSEMBLY.FCStd PLAN.json OUT.json
This checks place paths against previously placed parts. Contact endpoints, intended
interference, custom tools, and physical installation require separate evidence.
It never calls a sampled collision-free path a continuous clearance proof.
"""
import json, math, sys
import FreeCAD as A
import Part

EPS=1e-7
MAX_DEPTH=22
MAX_NODES=20000

def shifted(shape,v):
    s=shape.copy();s.translate(A.Vector(*v));return s

def certify(shape,obstacle,start,end):
    todo=[(start,end,0)];seen=0;minimum=float('inf')
    while todo:
        a,b,depth=todo.pop();seen+=1
        if seen>MAX_NODES:return {'pass':False,'reason':'certificate_complexity_limit','nodes':seen}
        m=[(x+y)/2 for x,y in zip(a,b)]
        half=math.sqrt(sum((x-y)**2 for x,y in zip(a,b)))/2
        s=shifted(shape,m)
        if s.common(obstacle).Volume>EPS:
            return {'pass':False,'reason':'interference','translation':m,'nodes':seen}
        d=s.distToShape(obstacle)[0];minimum=min(minimum,d)
        # Distance to a fixed set is 1-Lipschitz under translation.
        if d>half+EPS:continue
        if depth>=MAX_DEPTH or half<EPS:
            return {'pass':False,'reason':'contact_or_clearance_not_certified','translation':m,'nodes':seen,
                    'note':'A named-contact/seating proof may resolve this; do not call it physical impossibility.'}
        todo.extend([(m,b,depth+1),(a,m,depth+1)])
    return {'pass':True,'reason':'continuous_distance_bound','nodes':seen,'minimum_sampled_distance_mm':minimum}

def run(cad,planpath):
    doc=A.openDocument(cad)
    shapes={o.Label:o.Shape.copy() for o in doc.Objects if hasattr(o,'Shape') and not o.Shape.isNull() and o.Shape.Solids}
    if len(shapes)!=len([o for o in doc.Objects if hasattr(o,'Shape') and not o.Shape.isNull() and o.Shape.Solids]):
        raise ValueError('Duplicate CAD labels')
    plan=json.load(open(planpath));installed=set();out=[]
    for op in plan['operations']:
        if op['action']!='place':continue
        ids=op['instances'];path=op.get('translation_path',[])
        if not path or len(path)<2 or any(abs(x)>EPS for x in path[-1]):
            out.append({'id':op['id'],'pass':False,'reason':'invalid_path'});continue
        if any(x not in shapes or x in installed for x in ids):
            out.append({'id':op['id'],'pass':False,'reason':'missing_or_repeated_instance'});continue
        moving=Part.makeCompound([shapes[x] for x in ids]);results=[]
        # Even the first placement must begin at a nonzero outside offset.
        if max(math.sqrt(sum(v*v for v in x)) for x in path)<EPS:
            out.append({'id':op['id'],'pass':False,'reason':'zero_motion'});continue
        for obstacle in sorted(installed):
            for a,b in zip(path,path[1:]):
                r=certify(moving,shapes[obstacle],a,b)
                results.append({'obstacle':obstacle,**r})
                if not r['pass']:break
        out.append({'id':op['id'],'pass':all(x['pass'] for x in results),'pair_checks':results})
        installed.update(ids)
    return {'method':'conservative_continuous_translation_distance_bound_v1','operations':out,
            'placed':sorted(installed),'not_covered':sorted(set(shapes)-installed),
            'scope':'Placement clearance helper only. Does not certify intended contacts, threaded installation, tools, stability or whole assemblability.'}

if __name__=='__main__':
    try:r=run(sys.argv[1],sys.argv[2])
    except Exception as e:r={'error':str(e),'scope':'No certificate produced'}
    with open(sys.argv[3],'w') as f:json.dump(r,f,indent=2)
    print(json.dumps(r))
