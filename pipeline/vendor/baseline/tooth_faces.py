"""Deterministic finite-flank selection from actual planar or axial extruded CAD flanks."""
import sys, math
from pathlib import Path
import numpy as np
import FreeCAD as A
import Part
from common import read, write
from component_fem import expected_gear_loads

def choose(shape, load):
    band=load['radial_band']; xy=np.asarray(band['axis_xy_mm']); point=A.Vector(*load['moment_center_mm']); force=A.Vector(*load['force_N'])
    low,high=band['radii_mm']; zl,zh=band['axial_range_mm']; candidates=[]
    for i,f in enumerate(shape.Faces,1):
        kind=type(f.Surface).__name__
        if kind not in ('Plane','SurfaceOfExtrusion'): continue
        if kind=='SurfaceOfExtrusion' and abs(abs(f.Surface.Direction.z)-1)>1e-7: continue
        distance,points,_=f.distToShape(Part.Vertex(point))
        reference=f.CenterOfMass if kind=='Plane' else points[0][0]
        n=f.normalAt(*f.Surface.parameter(reference))
        if abs(n.z)>1e-7 or n.dot(force)>=-1e-8: continue
        b=f.BoundBox
        if min(b.ZMax,zh)-max(b.ZMin,zl)<1e-5: continue
        radii=[np.linalg.norm(np.array([v.Point.x,v.Point.y])-xy) for v in f.Vertexes]
        if not radii or min(radii)>high or max(radii)<low: continue
        candidates.append((i,f,n,distance))
    if not candidates: raise ValueError('No actual compressively oriented tooth flank intersects pitch band')
    seed=min(candidates,key=lambda row:(row[3],row[0])); selected={seed[0]}; todo=[seed]
    while todo:
        _,face,normal,_=todo.pop()
        for row in candidates:
            i,f,n,d=row
            if i in selected or n.dot(normal)<.8: continue
            if f.distToShape(face)[0]<1e-6: selected.add(i); todo.append(row)
    return sorted(selected)

def audit(run,output):
    run=Path(run);kin=read(run/'kinematics.json');rows=[]
    for p in read(run/'cad/inventory.json')['parts']:
        loads=expected_gear_loads(p['instance_id'],kin)
        if not loads: continue
        shape=Part.Shape();shape.read(str(run/'cad/parts'/(p['instance_id']+'.brep')))
        for j,l in enumerate(loads):
            try: rows.append(dict(part_id=p['instance_id'],load_index=j,faces=choose(shape,l),load=l,status='PASS'))
            except ValueError as exc: rows.append(dict(part_id=p['instance_id'],load_index=j,status='UNRESOLVED',reason=str(exc),load=l))
    result=dict(method='nearest-connected-compressive-flank-v3',patches=rows,
                scope='Nominal phase and finite pitch band; no rolling-contact pressure or phase sweep')
    write(output,result);return result
if __name__=='__main__': audit(*map(Path,sys.argv[1:]))
