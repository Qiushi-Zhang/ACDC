"""Bounded, linear, single-component CalculiX screening; mm, N, MPa.

This is a discrete benchmark, not a nonlinear assembly/contact solver or a
prediction of printed ultimate strength. Original CAD is never modified.
"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

RUNTIME = Path(os.environ.get('FEM_RUNTIME', '/opt/mechasent-runtime'))
MAX_NODES = 12000
MAX_ELEMENTS = 60000
WALL_SECONDS = 150


def budgeted_evaluate(spec, out):
    # Serialize numerical calls and audit their runtime; no aggregate time/attempt cutoff.
    ledger=Path(os.environ.get('FEM_BUDGET_LEDGER','/workspace/fem_budget.json'))
    ledger.parent.mkdir(parents=True,exist_ok=True)
    with ledger.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        state=json.loads(ledger.read_text()) if ledger.exists() else {'attempts':0,'elapsed_seconds':0,'runs':[]}
        state['attempts']+=1
        # Reserve a full attempt in advance so interruption cannot erase usage.
        reserved=WALL_SECONDS
        state['elapsed_seconds']+=reserved
        record={'output':str(out),'reserved_seconds':reserved,'status':'IN_PROGRESS'}
        state['runs'].append(record);dump(ledger,state)
        started=time.monotonic()
        def expired(*_):raise TimeoutError('Component numerical wall-time cap reached')
        old=signal.signal(signal.SIGALRM,expired)
        signal.setitimer(signal.ITIMER_REAL,reserved)
        try:
            result=evaluate(spec,out)
            record['status']=result['status']
            return result
        except BaseException:
            record['status']='ERROR'
            raise
        finally:
            signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
            elapsed=time.monotonic()-started
            state['elapsed_seconds']+=elapsed-reserved
            record['elapsed_seconds']=elapsed;dump(ledger,state)


def dump(path, data):
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False))


def run(command, cwd, seconds, log):
    env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
               CCX_NPROC_RESULTS='1', CCX_NPROC_STIFFNESS='1')
    with open(log, 'w') as f:
        p = subprocess.Popen(command, cwd=cwd, env=env, stdout=f,
                             stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = p.wait(timeout=max(.1, seconds))
        except BaseException:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            raise
    if code:
        raise RuntimeError(f'Process exit {code}; see {log}')


def read_mesh(path, include_entities=False):
    lines = Path(path).read_text().splitlines()
    i = lines.index('$Nodes'); n = int(lines[i+1])
    raw = np.array([[float(x) for x in line.split()] for line in lines[i+2:i+2+n]])
    ids = raw[:, 0].astype(int); xyz = raw[:, 1:]
    mapping = {int(v): j for j, v in enumerate(ids)}
    triangles = []; tets = []; entities = []
    i = lines.index('$Elements'); n = int(lines[i+1])
    for line in lines[i+2:i+2+n]:
        v = list(map(int, line.split())); kind = v[1]; node = v[3+v[2]:]
        if kind == 2:
            triangles.append([mapping[k] for k in node]); entities.append(v[4] if v[2]>=2 else -1)
        elif kind == 4: tets.append([mapping[k] for k in node])
        elif kind in (11, 29, 30): raise ValueError('Only first-order tetrahedra permitted')
    tri = np.array(triangles, dtype=int); tet = np.array(tets, dtype=int)
    if not len(tet) or not len(tri): raise ValueError('Empty volume/surface mesh')
    if len(ids)>MAX_NODES or len(tet)>MAX_ELEMENTS:
        raise ValueError(f'Mesh cap exceeded: {len(ids)}/{MAX_NODES} nodes, {len(tet)}/{MAX_ELEMENTS} tetrahedra')
    used = np.unique(tet)
    if len(used)!=len(ids): raise ValueError('Unused nodes in volume mesh')
    edges = xyz[tet[:, 1:]]-xyz[tet[:, :1]]
    volume = np.abs(np.linalg.det(edges))/6
    if np.any(volume<=1e-10): raise ValueError('Degenerate tetrahedra')
    # Every volume must belong to the same connected component.
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    a = np.repeat(tet[:, 0], 3); b = tet[:, 1:].reshape(-1)
    graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(len(ids),len(ids)))
    if connected_components(graph, directed=False, return_labels=False)!=1:
        raise ValueError('Disconnected component; export one physical solid')
    return (xyz, tri, tet, volume, np.array(entities,dtype=int)) if include_entities else (xyz, tri, tet, volume)


def selection_mask(points, selector, vertices=None, entities=None, outward_normals=None):
    if 'any_of' in selector:
        if not selector['any_of']:raise ValueError('Empty patch union')
        mask=np.logical_or.reduce([selection_mask(points,s,vertices,entities,outward_normals) for s in selector['any_of']])
    else:mask = np.ones(len(points),dtype=bool)
    if 'cad_face' in selector:
        if entities is None or 'mesh_entity' not in selector:raise ValueError('Unresolved CAD face identity')
        mask &= entities==selector['mesh_entity']
    if 'compressive_force_N' in selector:
        if outward_normals is None:raise ValueError('Missing outward mesh normals')
        force=np.asarray(selector['compressive_force_N'],float)
        mask &= outward_normals@force < -1e-8
    if 'radial_band' in selector:
        b=selector['radial_band'];center=np.array(b['axis_xy_mm'])
        if vertices is None:
            r=np.linalg.norm(points[:,:2]-center,axis=1)
            mask &= (r>=b['radii_mm'][0])&(r<=b['radii_mm'][1])
            mask &= (points[:,2]>=b['axial_range_mm'][0])&(points[:,2]<=b['axial_range_mm'][1])
        else:
            xy=vertices[:,:,:2]-center;other=np.roll(xy,-1,axis=1);edge=other-xy
            squared=np.sum(edge*edge,axis=2)
            t=np.clip(-np.sum(xy*edge,axis=2)/np.maximum(squared,1e-30),0,1)
            rmin=np.linalg.norm(xy+t[:,:,None]*edge,axis=2).min(axis=1)
            # If the axis lies inside the projected triangle, edge distances
            # alone overestimate its minimum radial extent. Degenerate vertical
            # projections are line segments and already handled above.
            cross=edge[:,:,0]*(-xy[:,:,1])-edge[:,:,1]*(-xy[:,:,0])
            area=np.abs(np.sum(xy[:,:,0]*other[:,:,1]-xy[:,:,1]*other[:,:,0],axis=1))
            inside=((cross>=-1e-12).all(axis=1)|(cross<=1e-12).all(axis=1))&(area>1e-12)
            rmin[inside]=0
            rmax=np.linalg.norm(xy,axis=2).max(axis=1)
            tol=64*np.finfo(float).eps*max(1.,float(np.max(np.abs(vertices))))
            mask &= (rmin>=b['radii_mm'][0]-tol)&(rmax<=b['radii_mm'][1]+tol)
            mask &= (vertices[:,:,2].min(axis=1)>=b['axial_range_mm'][0]-tol)&(vertices[:,:,2].max(axis=1)<=b['axial_range_mm'][1]+tol)
    if 'box' in selector:
        lo,hi=np.array(selector['box'],float)
        coordinates=points if vertices is None else vertices
        contained=(coordinates>=lo)&(coordinates<=hi)
        mask &= np.all(contained,axis=1) if vertices is None else np.all(contained,axis=(1,2))
    if 'plane' in selector:
        p=selector['plane']; normal=np.array(p['normal'],float)
        normal/=np.linalg.norm(normal)
        distance=(points-np.array(p['point']))@normal if vertices is None else (vertices-np.array(p['point']))@normal
        on_plane=np.abs(distance)<=p['tolerance_mm']
        mask &= on_plane if vertices is None else np.all(on_plane,axis=1)
    if 'cylinder' in selector:
        c=selector['cylinder']; axis=np.array(c.get('axis',[0,0,1]),float)
        axis/=np.linalg.norm(axis); delta=points-np.array(c['origin'],float)
        along=delta@axis; radial=np.linalg.norm(delta-along[:,None]*axis,axis=1)
        if vertices is None:mask &= np.abs(radial-c['radius_mm'])<=c['tolerance_mm']
        else:
            vd=vertices-np.array(c['origin'],float);va=vd@axis
            vr=np.linalg.norm(vd-va[:,:,None]*axis,axis=2)
            normals=np.cross(vertices[:,1]-vertices[:,0],vertices[:,2]-vertices[:,0]);normals/=np.linalg.norm(normals,axis=1)[:,None]
            mask &= np.all(np.abs(vr-c['radius_mm'])<=min(.001,c['tolerance_mm']),axis=1)&(np.abs(normals@axis)<.2)
        if 'axial_range_mm' in c:
            # These are the TRUE contact endpoints, not centroid exclusions.
            # A facet belongs to a contact only when every vertex lies within it.
            # Roundoff tolerance is numerical, not a physical contact extension.
            lo,hi=c['axial_range_mm']
            if not np.isfinite([lo,hi]).all() or hi<=lo:raise ValueError('Invalid contact interval')
            tol=64*np.finfo(float).eps*max(1,abs(lo),abs(hi),float(np.max(np.abs(vertices if vertices is not None else points))))
            a=along if vertices is None else va
            inside=(a>=lo-tol)&(a<=hi+tol)
            mask &= inside if vertices is None else np.all(inside,axis=1)
    if 'cone' in selector:
        c=selector['cone']; axis=np.array(c['axis'],float);axis/=np.linalg.norm(axis)
        delta=points-np.array(c['apex'],float);along=delta@axis
        radial=np.linalg.norm(delta-along[:,None]*axis,axis=1)
        if vertices is None:mask &= np.abs(radial-np.abs(along)*np.tan(c['semiangle_rad']))<=c['tolerance_mm']
        else:
            vd=vertices-np.array(c['apex'],float);va=vd@axis;vr=np.linalg.norm(vd-va[:,:,None]*axis,axis=2)
            normals=np.cross(vertices[:,1]-vertices[:,0],vertices[:,2]-vertices[:,0]);normals/=np.linalg.norm(normals,axis=1)[:,None]
            mask &= np.all(np.abs(vr-np.abs(va)*np.tan(c['semiangle_rad']))<=min(.001,c['tolerance_mm']),axis=1)&(np.abs(np.abs(normals@axis)-np.sin(c['semiangle_rad']))<.15)
    if not any(k in selector for k in ('box','plane','cylinder','cone','any_of','cad_face')):
        raise ValueError('Explicit finite patch selector required')
    return mask


def patch(xyz, triangles, selector, entities=None, outward_normals=None):
    mask=selection_mask(xyz[triangles].mean(axis=1),selector,xyz[triangles],entities,outward_normals)
    t=triangles[mask]
    if not len(t):raise ValueError('Patch selects no surface triangles')
    areas=np.linalg.norm(np.cross(xyz[t[:,1]]-xyz[t[:,0]],xyz[t[:,2]]-xyz[t[:,0]]),axis=1)/2
    nodes,inverse=np.unique(t,return_inverse=True)
    weights=np.bincount(inverse.ravel(),weights=np.repeat(areas/3,3))
    if len(nodes)<3 or areas.sum()<.01:raise ValueError('Patch too small')
    return nodes,weights,float(areas.sum())


def distribute(xyz,nodes,weights,force,moment,center):
    """Finite-area nodal traction with exactly prescribed resultant and moment."""
    r=xyz[nodes]-np.array(center,float); a=np.zeros((6,len(nodes)*3))
    for j,(x,y,z) in enumerate(r):
        a[:3,3*j:3*j+3]=np.eye(3)
        a[3:,3*j:3*j+3]=[[0,-z,y],[z,0,-x],[-y,x,0]]
    w=np.repeat(weights,3); target=np.r_[force,moment]
    aw=a*w
    f=w*(a.T@np.linalg.lstsq(aw@a.T,target,rcond=1e-12)[0])
    if np.linalg.norm(a@f-target)>1e-6*max(1,np.linalg.norm(target)):
        raise ValueError('Requested patch wrench cannot be distributed')
    return f.reshape(-1,3)


def parse_dat(path):
    groups={'stress':[],'force':[],'displacement':[]}; current=None; rows=[]
    def flush():
        nonlocal rows
        if current and rows:groups[current].append(np.array(rows,float))
        rows=[]
    for line in Path(path).read_text().splitlines():
        low=line.lower()
        new='stress' if 'stresses (' in low else 'force' if 'forces (' in low else 'displacement' if 'displacements (' in low else None
        if new:flush();current=new;continue
        if current:
            v=line.split()
            expected=8 if current=='stress' else 4
            if len(v)==expected:
                try: rows.append([float(x.replace('D','E')) for x in v])
                except ValueError:pass
    flush()
    return groups


def has_cad_faces(value):
    if isinstance(value,dict):return 'cad_face' in value or any(has_cad_faces(v) for v in value.values())
    if isinstance(value,list):return any(has_cad_faces(v) for v in value)
    return False


def surface_normals(xyz,tri,tet):
    """Orient each boundary triangle away from its unique volume owner."""
    owners={}
    for index,t in enumerate(tet):
        for omit in range(4):
            key=tuple(sorted(np.delete(t,omit)))
            owners.setdefault(key,[]).append(index)
    inner=[]
    for t in tri:
        adjacent=owners.get(tuple(sorted(t)),[])
        if len(adjacent)!=1:raise ValueError('Surface facet lacks unique volume owner')
        inner.append(xyz[tet[adjacent[0]]].mean(axis=0))
    vertices=xyz[tri];n=np.cross(vertices[:,1]-vertices[:,0],vertices[:,2]-vertices[:,0])
    norm=np.linalg.norm(n,axis=1)
    if np.any(norm<=1e-12):raise ValueError('Degenerate surface facet')
    n/=norm[:,None]
    sign=np.einsum('ij,ij->i',n,vertices.mean(axis=1)-inner)
    if np.any(np.abs(sign)<=1e-12):raise ValueError('Ambiguous surface orientation')
    n[sign<0]*=-1
    return n


def evaluate(spec,out):
    started=time.monotonic(); deadline=started+WALL_SECONDS
    shape=Path(spec['step']).resolve()
    if not shape.is_file():raise ValueError('Missing single-part STEP')
    # Resolution sequence is fixed. Coarsening is for resource enforcement only;
    # it is logged, never silently characterized as mesh convergence.
    mesh=None; attempts=[]
    for h in (0.8,1.2,1.8):
        geo=out/'mesh.geo'
        geo.write_text('SetFactory("OpenCASCADE");\nMerge '+json.dumps(str(shape))+';\n'
            +f'Mesh.MeshSizeMin={h}; Mesh.MeshSizeMax={h};\n'
            +'Mesh.MeshSizeFromCurvature=0; Mesh.MeshSizeExtendFromBoundary=0;\n'
            +'Mesh.ElementOrder=1; Mesh.Algorithm3D=1; Mesh.MshFileVersion=2.2;\n')
        if has_cad_faces(spec):
            dump(out/'mesh_input_spec.json',spec)
            run([sys.executable,str(Path(__file__).with_name('gmsh_faces.py')),str(RUNTIME),str(geo),str(out/'mesh.msh'),str(out/'mesh_input_spec.json'),str(out/'mesh_bound_spec.json')],out,
                min(40,deadline-time.monotonic()),out/f'mesh-{h}.log')
        else:
            run([str(RUNTIME/'AppRun'),'gmsh','-3',str(geo),'-o',str(out/'mesh.msh'),'-format','msh2','-nt','1'],out,
                min(40,deadline-time.monotonic()),out/f'mesh-{h}.log')
        try:
            mesh=read_mesh(out/'mesh.msh',include_entities=True);attempts.append({'h_mm':h,'accepted':True});dump(out/'mesh_attempts.json',attempts);break
        except ValueError as e:
            attempts.append({'h_mm':h,'accepted':False,'reason':str(e)})
            dump(out/'mesh_attempts.json',attempts)
            if 'cap exceeded' not in str(e):raise
    if mesh is None:raise ValueError('No mesh within fixed resource cap; '+attempts[-1]['reason'])
    xyz,tri,tet,volumes,entities=mesh
    normals=None
    if has_cad_faces(spec):
        spec=json.loads((out/'mesh_bound_spec.json').read_text())
        normals=surface_normals(xyz,tri,tet)
    fixed=[]; patch_records=[]
    for patch_index,s in enumerate(spec['fixed_patches']):
        try:nodes,w,area=patch(xyz,tri,s,entities,normals)
        except ValueError as exc:raise ValueError(f'Fixed patch {patch_index}: {exc}') from exc
        fixed.extend(nodes.tolist())
        patch_records.append({'kind':'fixed','node_count':len(nodes),'area_mm2':area,'selector':s})
    fixed=np.unique(fixed)
    if len(fixed)<3:raise ValueError('Insufficient supported area')
    loads=np.zeros_like(xyz)
    for load_index,l in enumerate(spec['loads']):
        try:nodes,w,area=patch(xyz,tri,l['selector'],entities,normals)
        except ValueError as exc:raise ValueError(f'Load patch {load_index}: {exc}') from exc
        if np.intersect1d(nodes,fixed).size:raise ValueError('Load and support patches overlap')
        f=distribute(xyz,nodes,w,l.get('force_N',[0,0,0]),l.get('moment_Nmm',[0,0,0]),l.get('moment_center_mm',[0,0,0]))
        loads[nodes]+=f
        patch_records.append({'kind':'load','node_count':len(nodes),'area_mm2':area,'definition':l})
    if np.linalg.norm(loads)<1e-10:raise ValueError('No applied load')
    fp=out/'part.inp'
    with fp.open('w') as f:
        f.write('*NODE,NSET=ALLN\n')
        for j,p in enumerate(xyz,1):f.write(f'{j},'+','.join(f'{x:.12g}' for x in p)+'\n')
        f.write('*ELEMENT,TYPE=C3D4,ELSET=ALLE\n')
        for j,t in enumerate(tet,1):f.write(f'{j},'+','.join(str(int(n)+1) for n in t)+'\n')
        f.write('*NSET,NSET=FIXED\n')
        for start in range(0,len(fixed),12):f.write(','.join(str(int(n)+1) for n in fixed[start:start+12])+'\n')
        f.write('*MATERIAL,NAME=PLA\n*ELASTIC\n2000,0.35\n*SOLID SECTION,ELSET=ALLE,MATERIAL=PLA\n*BOUNDARY\nFIXED,1,3\n')
        for sign in (1,-1):
            f.write('*STEP\n*STATIC\n*CLOAD,OP=NEW\n')
            for n,d in zip(*np.nonzero(np.abs(loads)>1e-14)):
                f.write(f'{n+1},{d+1},{sign*loads[n,d]:.12g}\n')
            f.write('*NODE PRINT,NSET=FIXED\nRF\n*NODE PRINT,NSET=ALLN\nU\n*EL PRINT,ELSET=ALLE\nS\n*END STEP\n')
    run([str(RUNTIME/'AppRun'),'ccx','-i','part'],out,deadline-time.monotonic(),out/'solver.log')
    groups=parse_dat(out/'part.dat')
    if any(len(v)!=2 for v in groups.values()):raise ValueError('Missing two complete signed solver results')
    result=[]
    for j,sign in enumerate((1,-1)):
        sr=groups['stress'][j];rr=groups['force'][j];ur=groups['displacement'][j]
        if len(sr)!=len(tet) or len(rr)!=len(fixed) or len(ur)!=len(xyz):raise ValueError('Incomplete solver output coverage')
        if not all(np.isfinite(v).all() for v in (sr,rr,ur)):raise ValueError('Nonfinite solver output')
        if set(rr[:,0].astype(int)-1)!=set(fixed.tolist()):raise ValueError('Reaction nodes mismatch')
        rxyz=xyz[rr[:,0].astype(int)-1];rf=rr[:,1:]
        external=sign*loads
        fres=rf.sum(axis=0)+external.sum(axis=0)
        mres=np.cross(rxyz,rf).sum(axis=0)+np.cross(xyz,external).sum(axis=0)
        fs=max(1,np.linalg.norm(external,axis=1).sum())
        ms=max(1,np.linalg.norm(np.cross(xyz,external),axis=1).sum())
        if np.linalg.norm(fres)/fs>.01 or np.linalg.norm(mres)/ms>.01:raise ValueError('Force/moment equilibrium residual exceeds 1%')
        stress=sr[:,2:];mat=np.zeros((len(stress),3,3))
        mat[:,0,0]=stress[:,0];mat[:,1,1]=stress[:,1];mat[:,2,2]=stress[:,2]
        mat[:,0,1]=mat[:,1,0]=stress[:,3];mat[:,0,2]=mat[:,2,0]=stress[:,4];mat[:,1,2]=mat[:,2,1]=stress[:,5]
        ev=np.linalg.eigvalsh(mat)
        ratios=np.stack([np.maximum(ev[:,2],0)/12,np.maximum(-ev[:,0],0)/20,(ev[:,2]-ev[:,0])/16],axis=1)
        k,mode=np.unravel_index(np.argmax(ratios),ratios.shape)
        disp=ur[:,1:];maxu=float(np.linalg.norm(disp,axis=1).max())
        if maxu>0.05*max(.1,float(np.ptp(xyz,axis=0).max())):raise ValueError('Small-displacement model validity exceeded')
        result.append({'torque_sign':sign,'status':'PASS' if float(ratios.max())<=1 else 'FAIL',
            'max_utilization':float(ratios.max()),'governing_element':int(sr[k,0]),
            'governing_mode':['tension','compression','maximum_shear'][mode],
            'governing_location_mm':xyz[tet[int(sr[k,0])-1]].mean(axis=0).tolist(),
            'max_tensile_MPa':float(np.maximum(ev[:,2],0).max()),
            'max_compressive_MPa':float(np.maximum(-ev[:,0],0).max()),
            'max_shear_MPa':float(((ev[:,2]-ev[:,0])/2).max()),
            'max_displacement_mm':maxu,'force_residual_fraction':float(np.linalg.norm(fres)/fs),
            'moment_residual_fraction':float(np.linalg.norm(mres)/ms),
            'applied_force_N':external.sum(axis=0).tolist(),
            'applied_moment_origin_Nmm':np.cross(xyz,external).sum(axis=0).tolist(),
            'reaction_force_N':rf.sum(axis=0).tolist(),
            'reaction_moment_origin_Nmm':np.cross(rxyz,rf).sum(axis=0).tolist()})
    return {'analysis_valid':True,'status':'PASS' if all(x['status']=='PASS' for x in result) else 'FAIL',
        'method':'fixed-resolution-linear-part-FEM-v1','step_sha256':hashlib.sha256(shape.read_bytes()).hexdigest(),
        'nodes':len(xyz),'elements':len(tet),'volume_mm3':float(volumes.sum()),'mesh_attempts':attempts,
        'material':{'E_MPa':2000,'nu':.35,'tensile_allowable_MPa':12,'compressive_allowable_MPa':20,'shear_allowable_MPa':8},
        'patches':patch_records,'cases':result,'elapsed_seconds':time.monotonic()-started,
        'limitations':'Prescribed finite-area loads and clamped patches; frozen contact/load sharing; linear isotropic solid PLA; fixed discretization, not a converged ultimate-strength certification.'}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('spec');parser.add_argument('output');args=parser.parse_args()
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True)
    if (out/'result.json').exists():raise SystemExit('Use a new output directory; preserve prior evidence')
    spec=json.loads(Path(args.spec).read_text());dump(out/'spec.json',spec)
    try:result=budgeted_evaluate(spec,out)
    except Exception as e:result={'analysis_valid':False,'status':'ERROR','error':str(e),'method':'fixed-resolution-linear-part-FEM-v1'}
    result['helper_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result['spec_sha256']=hashlib.sha256((out/'spec.json').read_bytes()).hexdigest()
    dump(out/'result.json',result);print(json.dumps(result))
    return 0 if result['analysis_valid'] else 2


if __name__=='__main__':raise SystemExit(main())
