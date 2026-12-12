"""Measure actual annular bearing-ring axial stops, without inferring from names."""
import sys,json,math
from pathlib import Path
from config import LEGACY
sys.path.insert(0,str(LEGACY))
from cad import objects
import numpy as np

def run(source,cache):
    data=json.loads((cache/'extraction.json').read_text()); sh=objects(source/'assembly.step')
    rings={b[k]['instance'] for b in data['documents']['rotational_support']['bearings'] for k in ('inner_ring','outer_ring')}
    rows=[]; seen=set()
    for name in sorted(rings):
        cyl=[f for f in data['parts'][name]['faces'] if f['type']=='Cylinder']
        radii=sorted({f['Radius'] for f in cyl}); xy=cyl[0]['Center'][:2]
        if len(radii)!=2: raise ValueError('Bearing ring is not a two-radius proxy')
        for i,face in enumerate(sh[name].Faces,1):
            if type(face.Surface).__name__!='Plane': continue
            n=face.normalAt(*face.Surface.parameter(face.CenterOfMass))
            if abs(n.z)<.999999: raise ValueError('Only common-Z-axis bearings admitted')
            z=face.CenterOfMass.z
            for other,shape in sh.items():
                if other==name or shape.BoundBox.ZMax<z-1e-6 or shape.BoundBox.ZMin>z+1e-6:continue
                for j,f in enumerate(shape.Faces,1):
                    if type(f.Surface).__name__!='Plane' or abs(f.CenterOfMass.z-z)>1e-6:continue
                    normal=f.normalAt(*f.Surface.parameter(f.CenterOfMass))
                    if n.dot(normal)>-1+1e-6:continue
                    common=face.common(f);area=common.Area
                    if area<1e-5:continue
                    key=tuple(sorted((name+':'+str(i),other+':'+str(j))))
                    if key in seen:continue
                    seen.add(key)
                    pts,tris=common.tessellate(.003)
                    footprint=[[list(pts[k])[:2] for k in t] for t in tris]
                    rows.append(dict(id='stop_'+name+'_'+str(i)+'_'+other+'_'+str(j),a=name,b=other,
                       point_mm=list(face.CenterOfMass),normal=list(n),area_mm2=area,
                       patches=[dict(body=b,faces=[k],footprint_xy=footprint,expected_area_mm2=area)
                         for b,k in [(name,i),(other,j)]]))
    (cache/'shoulders.json').write_text(json.dumps(rows,indent=2)+'\n'); print('Measured',len(rows),'annular stops')
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
