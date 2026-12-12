"""Uniform nominal meshing with bounded, geometry-only conformance retry.

A retry extends the existing CAD boundary discretization into the interior.
The nominal target, 48 minimum circle nodes and all acceptance limits remain
identical for every solid. Neither role nor computed stress chooses a mesh.
"""
import sys,json,subprocess,time,hashlib,shutil
from pathlib import Path
from config import ROOT,RUNTIME,LEGACY
from runtime_env import clean_env

STRATEGIES=(0,1)

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def mesh_geometry(step,h,extension):
    if h!=.6 or extension not in STRATEGIES:raise ValueError('Uniform nominal 0.6 mm mesh policy required')
    return ('SetFactory("OpenCASCADE");\nGeometry.OCCFixDegenerated=0; Geometry.OCCFixSmallEdges=0; Geometry.OCCFixSmallFaces=0; Geometry.OCCSewFaces=0; Geometry.OCCMakeSolids=0; Geometry.OCCScaling=1;\nMerge '+json.dumps(str(step.resolve()))+';\n'
        +f'Mesh.MeshSizeMin={h}; Mesh.MeshSizeMax={h};\n'
        +f'Mesh.MeshSizeFromCurvature=0; Mesh.MeshSizeExtendFromBoundary={extension}; '
        +'Mesh.MinCircleNodes=48; Mesh.ElementOrder=1; Mesh.Algorithm=6; Mesh.Algorithm3D=1; Mesh.MshFileVersion=2.2; Mesh.Optimize=1;\n')

def fidelity(path,volume):
    sys.path.insert(0,str(LEGACY/'helpers'));import fast_fem
    fast_fem.MAX_NODES=360000;fast_fem.MAX_ELEMENTS=1800000
    arrays=fast_fem.read_mesh(path,True)
    v=float(arrays[3].sum())
    if not volume>0:raise ValueError('Invalid CAD volume')
    return dict(mesh_volume_mm3=v,CAD_volume_mm3=volume,relative_volume_error=abs(v-volume)/volume,
        nodes=len(arrays[0]),elements=len(arrays[2]))

def run(cad,out,h):
    if h!=.6:raise ValueError('Uniform nominal 0.6 mm mesh policy required')
    out.mkdir(parents=True,exist_ok=True)
    data=json.loads((cad/'extraction.json').read_text());stats=[]
    for name,part in data['parts'].items():
        from body_scope import rigid_bodies
        if name in rigid_bodies(data):continue
        dest=out/name;dest.mkdir(exist_ok=True);start=time.monotonic();step=cad/'parts'/(name+'.brep')
        if sha(step)!=part['brep_sha256']:raise ValueError('Native BRep provenance mismatch: '+name)
        settings=dict(nominal_h_mm=h,local_h_mm=h,min_circle_nodes=48,
            part_brep_sha256=sha(step),geometry_transport="exact-evaluated-BRep-no-healing",binder_sha256=sha(ROOT/'gmsh_bind.py'),mesher_sha256=sha(__file__),
            boundary_extension_strategies=list(STRATEGIES),selection='first geometry-valid mesh; independent of stress and role')
        cached=(dest/'settings.json').exists() and json.loads((dest/'settings.json').read_text())==settings
        receipt=json.loads((dest/'geometry_acceptance.json').read_text()) if (dest/'geometry_acceptance.json').exists() else None
        if cached and receipt:
            cached=all((dest/n).is_file() and sha(dest/n)==v for n,v in receipt['accepted_artifact_hashes'].items())
            if cached:cached=fidelity(dest/'mesh.msh',part['volume_mm3'])['relative_volume_error']<=.04
        if not cached:
            attempts=[];accepted=None
            for extension in STRATEGIES:
                trial=dest/('boundary_extension_'+str(extension));trial.mkdir(exist_ok=False)
                (trial/'spec.json').write_text(json.dumps(dict(faces=part['faces'],volume_mm3=part['volume_mm3'],geometry_transport='exact-evaluated-BRep-no-healing',brep_sha256=part['brep_sha256'])))
                (trial/'mesh.geo').write_text(mesh_geometry(step,h,extension))
                with (trial/'gmsh.log').open('w') as log:
                    subprocess.run(['/usr/bin/python3',str(ROOT/'gmsh_bind.py'),str(RUNTIME),str(trial/'mesh.geo'),
                        str(trial/'mesh.msh'),str(trial/'spec.json'),str(trial/'bound.json')],
                        env=clean_env(trial),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
                audit=fidelity(trial/'mesh.msh',part['volume_mm3'])
                audit.update(boundary_extension=extension,nominal_h_mm=h,accepted=audit['relative_volume_error']<=.04)
                (trial/'geometry_audit.json').write_text(json.dumps(audit,indent=2)+'\n');attempts.append(audit)
                if audit['accepted']:
                    accepted=trial;break
            if accepted is None:
                (dest/'geometry_failure.json').write_text(json.dumps(dict(attempts=attempts,score=None,physical_strength_verdict=None),indent=2)+'\n')
                raise ValueError('Mesh/CAD fidelity >4% after bounded conformance attempts: '+name)
            artifacts=['mesh.msh','bound.json','mesh.geo','spec.json','mesh_face_identity.json','occ_faces.json']
            for n in artifacts:shutil.copyfile(accepted/n,dest/n)
            receipt=dict(attempts=attempts,accepted_boundary_extension=attempts[-1]['boundary_extension'],
                accepted_artifact_hashes={n:sha(dest/n) for n in artifacts})
            (dest/'geometry_acceptance.json').write_text(json.dumps(receipt,indent=2)+'\n')
            (dest/'settings.json').write_text(json.dumps(settings,indent=2)+'\n')
        stats.append(dict(part=name,seconds=time.monotonic()-start,geometry_acceptance=receipt));print(name,round(stats[-1]['seconds'],2),'boundary_extension',receipt['accepted_boundary_extension'],flush=True)
    (out/'meshing.json').write_text(json.dumps(dict(nominal_h_mm=h,parts=stats),indent=2)+'\n')
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]),float(sys.argv[3]))
