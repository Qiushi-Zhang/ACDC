"""FreeCAD: immutable B-rep measurements, world-space part exports, compact summary.
Native/STEP are inventoried independently. Compare before relying on native data.
"""
import argparse,json,hashlib,re
from pathlib import Path
import FreeCAD as App
import Part,MeshPart

def main():
    ap=argparse.ArgumentParser();ap.add_argument('document');ap.add_argument('output');a=ap.parse_args()
    source=Path(a.document).resolve();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    doc=App.openDocument(str(source)) if source.suffix.lower()=='.fcstd' else App.newDocument('Inventory')
    if source.suffix.lower()!='.fcstd':
        import Import
        Import.insert(str(source),doc.Name)
    parts=[];seen=set()
    def box(b):return [[b.XMin,b.YMin,b.ZMin],[b.XMax,b.YMax,b.ZMax]]
    for obj in doc.Objects:
        if not hasattr(obj,'Shape') or obj.Shape.isNull() or not obj.Shape.Solids:continue
        if getattr(obj,'TypeId','') in ('App::Part','PartDesign::Body') and getattr(obj,'Group',[]):continue
        if len(obj.Shape.Solids)!=1:raise ValueError(obj.Name+' must contain one physical solid')
        # Shape includes local placement; add only ancestor placement, once.
        s=obj.Shape.copy()
        if hasattr(obj,'getGlobalPlacement'):s.Placement=obj.getGlobalPlacement().multiply(obj.Placement.inverse()).multiply(s.Placement)
        name=obj.Label if re.fullmatch(r'[A-Za-z0-9_]+',obj.Label) else obj.Name
        if name in seen:raise ValueError('Ambiguous duplicate occurrence label '+name)
        seen.add(name)
        if not s.isValid():raise ValueError(name+' has invalid B-rep')
        solid=s.Solids[0];I=solid.MatrixOfInertia
        # useTriangulation=False avoids bounds changing after an STL tessellation.
        faces=[{'face':i,'surface':str(type(f.Surface)),'area_mm2':f.Area,'center_mm':list(f.CenterOfMass),'bbox_mm':box(f.optimalBoundingBox(False,False))} for i,f in enumerate(s.Faces,1)]
        part={'instance_id':name,'cad_object_name':obj.Name,'label':obj.Label,'volume_mm3':solid.Volume,
              'bbox_mm':box(s.optimalBoundingBox(False,False)),'center_mm':list(solid.CenterOfMass),
              'inertia_com_mm5':[[getattr(I,'A%d%d'%(i,j)) for j in (1,2,3)] for i in (1,2,3)],'faces':faces,
              'step':str(out/(name+'.step')),'stl':str(out/(name+'.stl'))}
        s.exportStep(str(out/(name+'.step')))
        MeshPart.meshFromShape(Shape=s,LinearDeflection=.02,AngularDeflection=.1,Relative=False).write(str(out/(name+'.stl')))
        (out/(name+'.json')).write_text(json.dumps(part,indent=2));parts.append({k:v for k,v in part.items() if k!='faces'})
    if not parts:raise ValueError('No physical solids inventoried')
    (out/'inventory.json').write_text(json.dumps({'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'parts':parts},indent=2))
    print(json.dumps({'parts':len(parts),'inventory':str(out/'inventory.json')}))
if __name__=='__main__':main()
