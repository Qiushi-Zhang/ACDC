"""Bind CAD surface mass properties to unique OCC entities before meshing.

The same OCC model supplies identity and surface element tags. Ambiguous or
missing identity is an adapter error, never a bounding-box fallback.
"""
import copy
import ctypes as C
import json
import sys
from pathlib import Path
import numpy as np


def bind_faces(spec, faces):
    result=copy.deepcopy(spec)
    used=[]
    def walk(value):
        if isinstance(value,dict):
            if 'cad_face' in value:
                wanted=value['cad_face']
                matches=[]
                for face in faces:
                    # Compare tensor error to its norm: off-diagonal roundoff
                    # near zero must not defeat an otherwise unique identity.
                    wi=np.asarray(wanted['inertia_com_mm4']);fi=np.asarray(face['inertia_com_mm4'])
                    if (np.allclose(wanted['area_mm2'],face['area_mm2'],rtol=1e-6,atol=1e-5)
                        and np.allclose(wanted['center_mm'],face['center_mm'],rtol=0,atol=1e-5)
                        and np.linalg.norm(wi-fi)<=1e-5+1e-6*np.linalg.norm(wi)):
                        matches.append(face['tag'])
                if len(matches)!=1:
                    near=sorted(faces,key=lambda f:np.linalg.norm(np.array(wanted['center_mm'])-f['center_mm']))[:2]
                    raise ValueError('CAD surface identity missing or ambiguous: '+str(matches)+' wanted='+str(wanted)+' nearest='+str(near))
                value['mesh_entity']=matches[0]
                used.append(matches[0])
            for v in value.values():walk(v)
        elif isinstance(value,list):
            for v in value:walk(v)
    walk(result)
    if len(used)!=len(set(used)) or set(used)!={f['tag'] for f in faces}:
        raise ValueError('CAD/OCC surface mapping is not a complete bijection')
    return result


def mesh(runtime,geo,output,spec_path,bound_path):
    paths=sorted((Path(runtime)/'usr/lib').glob('libgmsh.so*'))
    if not paths:raise RuntimeError('Runtime Gmsh shared library unavailable')
    lib=C.CDLL(str(paths[0]))
    def call(name,*args):
        error=C.c_int();getattr(lib,name)(*args,C.byref(error))
        if error.value:raise RuntimeError(name+' failed: '+str(error.value))
    def option(name,value):call('gmshOptionSetNumber',C.c_char_p(name.encode()),C.c_double(value))
    call('gmshInitialize',C.c_int(0),C.POINTER(C.c_char_p)(),C.c_int(0),C.c_int(0))
    try:
        option('General.NumThreads',1)
        call('gmshOpen',C.c_char_p(str(geo).encode()))
        tags=C.POINTER(C.c_int)();size=C.c_size_t()
        call('gmshModelOccGetEntities',C.byref(tags),C.byref(size),C.c_int(2))
        entities=[tags[i+1] for i in range(0,size.value,2)];lib.gmshFree(tags)
        faces=[]
        for tag in entities:
            dim,entity=C.c_int(2),C.c_int(tag)
            area=C.c_double();xyz=[C.c_double() for _ in range(3)]
            call('gmshModelOccGetMass',dim,entity,C.byref(area))
            call('gmshModelOccGetCenterOfMass',dim,entity,*(C.byref(v) for v in xyz))
            inertia=C.POINTER(C.c_double)();n=C.c_size_t()
            call('gmshModelOccGetMatrixOfInertia',dim,entity,C.byref(inertia),C.byref(n))
            if n.value!=9:raise ValueError('Invalid surface inertia tensor')
            matrix=[[inertia[3*i+j] for j in range(3)] for i in range(3)];lib.gmshFree(inertia)
            faces.append(dict(tag=tag,area_mm2=area.value,center_mm=[v.value for v in xyz],inertia_com_mm4=matrix))
        Path(bound_path).with_name('occ_faces.json').write_text(json.dumps(faces,indent=2))
        raw=json.loads(Path(spec_path).read_text())
        spec=bind_faces(raw,faces)
        if 'volume_mm3' in raw:
            tags=C.POINTER(C.c_int)();size=C.c_size_t()
            call('gmshModelOccGetEntities',C.byref(tags),C.byref(size),C.c_int(3))
            solids=[tags[i+1] for i in range(0,size.value,2)];lib.gmshFree(tags)
            if len(solids)!=1:raise ValueError('Native BRep must bind exactly one solid')
            volume=C.c_double()
            call('gmshModelOccGetMass',C.c_int(3),C.c_int(solids[0]),C.byref(volume))
            if not np.isclose(volume.value,raw['volume_mm3'],rtol=1e-8,atol=1e-5):
                raise ValueError('Native BRep volume differs from evaluated CAD')
            spec['native_transport_volume_mm3']=volume.value
        call('gmshModelMeshGenerate',C.c_int(3))
        call('gmshWrite',C.c_char_p(str(output).encode()))
        Path(bound_path).write_text(json.dumps(spec,indent=2,allow_nan=False))
        Path(bound_path).with_name('mesh_face_identity.json').write_text(json.dumps({'method':'complete-bijective-OCC-area-center-inertia','geometry_transport':raw.get('geometry_transport'),'brep_sha256':raw.get('brep_sha256'),'surfaces':faces},indent=2,allow_nan=False))
    finally:call('gmshFinalize')


if __name__=='__main__':mesh(*sys.argv[1:])
