"""Coupled assembly FEM under the explicitly seated, linear nominal profile.

Only eight external insert-hole surfaces are fixed. Interfaces use work-
conjugate distributing couplings on measured finite CAD patches. Unknown
geometry/contact laws are errors, never implicit welds or zero-load passes.
"""
import sys,json,time,gc
from pathlib import Path
import numpy as np
from scipy import sparse,linalg
from config import LEGACY,MATERIALS,TORQUE_NMM,PROFILE
sys.path.insert(0,str(LEGACY/'helpers'))
import fast_fem
from fem import L,rigid,projector,local_response,stress,utilization,stiffness,valid_response,rigid_stress_residual
from ports import integrate
from criteria import decide
fast_fem.MAX_NODES=360000;fast_fem.MAX_ELEMENTS=1800000

def dump(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
def refpatch(ref):
    name,n=ref.rsplit(':Face',1);return dict(body=name,faces=[int(n)])

def patch_nodes(mesh,patch):
    xyz,tri,tet,vol,ent=mesh['arrays'];bound=mesh['bound']
    tags=[bound[n-1]['mesh_entity'] for n in patch['faces']]
    ids=np.flatnonzero(np.isin(ent,tags));t=tri[ids];p=xyz[t].mean(axis=1)
    mask=np.ones(len(t),bool)
    if 'axial_range_mm' in patch:
        z=p@np.asarray(patch['axis']);a,b=patch['axial_range_mm'];mask&=(z>=a-1e-7)&(z<=b+1e-7)
    if 'radial_band' in patch:
        b=patch['radial_band'];r=np.linalg.norm(p[:,:2]-b['axis_xy_mm'],axis=1)
        mask&=(r>=b['radii_mm'][0]-1e-7)&(r<=b['radii_mm'][1]+1e-7)
        mask&=(p[:,2]>=b['axial_range_mm'][0]-1e-7)&(p[:,2]<=b['axial_range_mm'][1]+1e-7)
    if 'footprint_xy' in patch:
        inside=np.zeros(len(p),bool)
        for corners in patch['footprint_xy']:
            a,b,c=np.asarray(corners);v=b-a;w=c-a;det=v[0]*w[1]-v[1]*w[0]
            if abs(det)<1e-15:continue
            q=p[:,:2]-a;u=(q[:,0]*w[1]-q[:,1]*w[0])/det;v1=(v[0]*q[:,1]-v[1]*q[:,0])/det
            inside|=(u>=-1e-7)&(v1>=-1e-7)&(u+v1<=1+1e-7)
        mask&=inside
    t=t[mask]
    if not len(t):raise ValueError('Empty mesh patch '+str({k:v for k,v in patch.items() if k!='footprint_xy'}))
    area=np.linalg.norm(np.cross(xyz[t[:,1]]-xyz[t[:,0]],xyz[t[:,2]]-xyz[t[:,0]]),axis=1)/2
    nodes,inv=np.unique(t.ravel(),return_inverse=True);weights=np.bincount(inv,weights=np.repeat(area/3,3))
    if len(nodes)<3 or weights.sum()<1e-8:raise ValueError('Insufficient finite patch')
    return nodes,weights,float(area.sum())

def compile_object(data,model,meshes):
    parts=data['parts']
    motors=[b['id'] for b in model['bodies'] if b['behavior']=='rigid']
    if {b['id'] for b in model['bodies']}!=set(parts):raise ValueError('Model body coverage differs')
    rows=[]; audit=[];cache={};bodycols={n:(6 if n in motors else meshes[n]['arrays'][0].size) for n in parts}
    def port(patch,point):
        name=patch['body'];key=(json.dumps(patch,sort_keys=True),tuple(point))
        if key in cache:return cache[key]
        if name in motors:
            Q=np.eye(6);Q[:3,:]=rigid(np.array([point]),parts[name]['center_mm']);cols=np.arange(6);area=None
        else:
            cols,Q,area=integrate(meshes[name],patch,point)
        cache[key]=(cols,Q,area);return cache[key]
    def add(identity,patches,point,directions,kind):
        if len(patches)!=2:raise ValueError('Two-sided coupling required')
        ports=[port(p,point) for p in patches]
        start=len(rows)
        for direction in directions:
            terms=[]
            for sense,p,(cols,Q,area) in zip((1,-1),patches,ports):
                vals=sense*np.asarray(direction)@Q
                terms.append((p['body'],cols,vals))
            rows.append(terms)
        audit.append(dict(id=identity,kind=kind,rows=[start,len(rows)],bodies=[p['body'] for p in patches],point_mm=list(point),
           patch_areas_mm2=[v[2] for v in ports],face_refs=[[p['body']+':Face'+str(f) for f in p['faces']] for p in patches]))
    couplings,fixedrefs=model['couplings'],model['anchors']
    for c in couplings:add(c['id'],c['patches'],c['point_mm'],c['directions'],c['kind'])
    mats={}
    for name in parts:
        rr=[];cc=[];vv=[]
        for i,row in enumerate(rows):
            for n,c,v in row:
                if n==name:rr.extend([i]*len(c));cc.extend(c.tolist());vv.extend(v.tolist())
        mats[name]=sparse.coo_matrix((vv,(rr,cc)),shape=(len(rows),bodycols[name])).tocsr()
    fixed={n:[] for n in parts};anchor_audit=[]
    for ref in fixedrefs:
        p=refpatch(ref);f=parts[p['body']]['faces'][p['faces'][0]-1]
        if f['cad_face']['area_mm2']<=1e-8:raise ValueError('External anchor requires positive-area measured patch')
        if p['body'] in motors:
            fixed[p['body']].extend(range(6))
            anchor_audit.append(dict(face=ref,rigid_coordinates_fixed=6,area_mm2=f['cad_face']['area_mm2']))
        else:
            nodes,w,area=patch_nodes(meshes[p['body']],p)
            fixed[p['body']].extend((3*nodes[:,None]+np.arange(3)).ravel().tolist())
            anchor_audit.append(dict(face=ref,nodes=len(nodes),area_mm2=area))
    fixed={n:np.unique(v).astype(int) for n,v in fixed.items()}
    return mats,fixed,audit,anchor_audit

def compile_model(data,shoulders,meshes,sign,proposal=None):
    from general_model import for_experiment
    _,model,rotor,stator=for_experiment(data,shoulders,sign,proposal)
    return (*compile_object(data,model,meshes),rotor,stator)


def run(cad,meshdir,out,sign):
    started=time.monotonic();out.mkdir(parents=True,exist_ok=True)
    data=json.loads((cad/'extraction.json').read_text());shoulders=json.loads((cad/'shoulders.json').read_text());parts=data['parts'];meshes={}
    for name,part in parts.items():
        from body_scope import rigid_bodies
        if name in rigid_bodies(data):continue
        a=fast_fem.read_mesh(meshdir/name/'mesh.msh',True)
        error=abs(a[3].sum()-part['volume_mm3'])/part['volume_mm3']
        if error>.04:raise ValueError('Mesh/CAD volume error >4% '+name+' '+str(error))
        meshes[name]=dict(arrays=a,bound=json.loads((meshdir/name/'bound.json').read_text())['faces'],volume_error=error)
    from general_model import for_experiment,digest
    proposals=json.loads((cad/'model_proposals.json').read_text()) if (cad/'model_proposals.json').exists() else {}
    _,model,_,_=for_experiment(data,shoulders,sign,proposals.get(str(sign)))
    dump(out/'model.json',model)
    C,fixed,audit,anchors,rotor,stator=compile_model(data,shoulders,meshes,sign,proposals.get(str(sign)))
    dump(out/'interfaces.json',dict(interfaces=audit,anchors=anchors))
    m=next(iter(C.values())).shape[0];S=np.zeros((m,m));gram=np.zeros((m,m));Gblocks=[];body=[];qoffset=0
    for name,part in parts.items():
        c=C[name];active=np.flatnonzero(c.getnnz(axis=1));ca=c[active];gram+=np.asarray((c@c.T).todense())
        if name in rigid_bodies(data):
            X=np.zeros((6,len(active)));Z=np.eye(6)[:,np.setdiff1d(np.arange(6),fixed[name])];smallS=np.zeros((len(active),len(active)));g=ca@Z
        else:
            a=meshes[name]['arrays'];cached=out/(name+'_response.npz');reused=False
            if cached.exists():
                with np.load(cached) as old:X=old['X'];Z=old['Z'];old_active=old['active']
                if np.array_equal(active,old_active):
                    K,kernel=stiffness(a[0],a[2],MATERIALS[part['material']]['E'],MATERIALS[part['material']]['nu']);del kernel
                    reused=valid_response(a[0],K,ca,fixed[name],X,Z);del K
                if reused:smallS=np.asarray(ca@X);g=np.asarray(ca@Z);print('validated cached response',name,flush=True)
            if not reused:
                X,Z,smallS,g,K,kernel=local_response(a[0],a[2],MATERIALS[part['material']],ca,fixed[name]);del K,kernel
        S[np.ix_(active,active)]+=smallS
        G=np.zeros((m,Z.shape[1]));G[active]=g;Gblocks.append(G)
        np.savez_compressed(out/(name+'_response.npz'),X=X,Z=Z,active=active)
        body.append(dict(name=name,qoffset=qoffset,qsize=Z.shape[1]));qoffset+=Z.shape[1]
        print('condensed',name,'DOF',c.shape[1],'rows',len(active),'rigid_modes',Z.shape[1],flush=True)
        del X,Z,g;gc.collect()
    G=np.concatenate(Gblocks,axis=1);F=np.zeros(qoffset)
    for n,wrench in model['loads'].items():
        b=next(b for b in body if b['name']==n)
        with np.load(out/(n+'_response.npz')) as response:
            F[b['qoffset']:b['qoffset']+b['qsize']]=response['Z'].T@np.asarray(wrench)
    from quotient import solve as solve_quotient
    lam,q,null_modes,quotient_certificate=solve_quotient(S,G,F,gram)
    interface_res=quotient_certificate['interface_relative_residual']
    rigid_res=quotient_certificate['rigid_equilibrium_relative_residual']
    dump(out/'generalized_solution.json',dict(lambda_values=lam.tolist(),rigid_coordinates=q.tolist(),body_order=body,
        constraints=m,independent_constraints=quotient_certificate['independent_constraints'],
        interface_relative_residual=interface_res,rigid_equilibrium_relative_residual=rigid_res,
        quotient_certificate=quotient_certificate,null_basis=null_modes.tolist()))
    summaries=[];force_total=np.zeros(3);moment_total=np.zeros(3);energy=0.;work=F@q;motor_rotations=[]
    for b in body:
        name=b['name'];saved=np.load(out/(name+'_response.npz'));a=saved['active'];qq=q[b['qoffset']:b['qoffset']+b['qsize']]
        u=-saved['X']@lam[a]+saved['Z']@qq
        if name in rigid_bodies(data):
            motor_rotations.append(float(np.linalg.norm(u[3:])/L))
            external=np.asarray(model['loads'].get(name,np.zeros(6)))
            reaction=np.asarray(C[name].T@lam).ravel()-external
            free=np.setdiff1d(np.arange(6),fixed[name])
            if np.linalg.norm(reaction[free])>1e-5*max(1.,np.linalg.norm(external),np.linalg.norm(C[name].T@lam)):
                raise ValueError('Rigid body equilibrium failed '+name)
            applied=np.zeros(6);applied[fixed[name]]=reaction[fixed[name]]
            force_total+=applied[:3]
            moment_total+=L*applied[3:]+np.cross(parts[name]['center_mm'],applied[:3])
            dump(out/(name+'_rigid.json'),dict(body=name,displacement=u.tolist(),fixed_coordinates=fixed[name].tolist(),
                external_generalized_load=external.tolist(),support_generalized_reaction=applied.tolist(),stress=None))
            continue
        mesh=meshes[name];xyz,tri,tets,vol,ent=mesh['arrays'];mat=MATERIALS[parts[name]['material']]
        K,kernel=stiffness(xyz,tets,mat['E'],mat['nu']);internal=K@u;loads=-np.asarray(C[name].T@lam).ravel();r=internal-loads
        free=np.setdiff1d(np.arange(len(u)),fixed[name]);res=np.linalg.norm(r[free])/max(1e-9,np.linalg.norm(loads))
        if res>1e-5:raise ValueError('Nodal equilibrium failed '+name+' '+str(res))
        reaction=np.zeros_like(u);reaction[fixed[name]]=r[fixed[name]];rv=reaction.reshape(-1,3)
        force_total+=rv.sum(axis=0);moment_total+=np.cross(xyz,rv).sum(axis=0);energy+=u@internal
        # Verify all six body rigid fields have zero element strain. Any free
        # global mode is a linear combination of these fields.
        Zrigid=rigid(xyz,xyz.mean(axis=0))
        gauge_stress=rigid_stress_residual(kernel,Zrigid)
        if gauge_stress>1e-6:raise ArithmeticError('Gauge changes elastic stress')
        s,p,vm=stress(kernel,u);util=utilization(p,vm,mat);i=int(util.argmax());iv=int(vm.argmax())
        dis=np.linalg.norm(u.reshape(-1,3),axis=1);span=np.linalg.norm(np.ptp(xyz,axis=0))
        center=xyz.mean(axis=0);rb=projector(xyz,np.ones(len(xyz)),center)@u
        elastic=u-rigid(xyz,center)@rb
        elastic_fraction=float(np.linalg.norm(elastic.reshape(-1,3),axis=1).max()/span)
        rotation=float(np.linalg.norm(rb[3:])/L)
        np.savez_compressed(out/(name+'_field.npz'),xyz=xyz,tets=tets,displacement_mm=u.reshape(-1,3),
          stress_MPa=s,principal_MPa=p,von_mises_MPa=vm,utilization=util,reaction_N=rv,applied_N=loads.reshape(-1,3))
        row=dict(part=name,material=parts[name]['material'],nodes=len(xyz),elements=len(tets),
           max_von_mises_MPa=float(vm[iv]),max_tension_MPa=float(max(0,p[:,2].max())),
           max_compression_MPa=float(max(0,-p[:,0].min())),max_shear_MPa=float(((p[:,2]-p[:,0])/2).max()),
           max_utilization=float(util[i]),safety_factor=float(1/util[i]) if util[i]>1e-15 else None,
           max_displacement_mm=float(dis.max()),displacement_span_fraction=float(dis.max()/span),
           elastic_displacement_span_fraction=elastic_fraction,body_rotation_rad=rotation,
           hotspot_mm=xyz[tets[i]].mean(axis=0).tolist(),von_mises_hotspot_mm=xyz[tets[iv]].mean(axis=0).tolist(),
           equilibrium_relative_residual=float(res),mesh_volume_relative_error=mesh['volume_error'],
           gauge_unit_mode_stress_residual_MPa=gauge_stress,
           reaction_force_N=rv.sum(axis=0).tolist(),reaction_moment_origin_Nmm=np.cross(xyz,rv).sum(axis=0).tolist())
        summaries.append(row);print('field',name,'VM',round(row['max_von_mises_MPa'],5),'util',round(row['max_utilization'],5),flush=True)
        del K,kernel,internal,s,p,vm;gc.collect()
    energy_error=abs(energy-work)/max(1e-12,abs(work));moment_error=np.linalg.norm(moment_total)/TORQUE_NMM
    force_error=np.linalg.norm(force_total)/max(1.,TORQUE_NMM/10)
    gear_forces=[dict(id=a['id'],normal_force_N=float(lam[a['rows'][0]])) for a in audit if a['kind']=='finite_flank_pitch_normal']
    linear_regime=all(p['elastic_displacement_span_fraction']<.05 and p['body_rotation_rad']<.1 for p in summaries) and max(motor_rotations)<.1
    numerical_valid=max(energy_error,moment_error,force_error)<1e-5 and all(g['normal_force_N']>=-1e-7 for g in gear_forces)
    worst=max(summaries,key=lambda p:p['max_utilization']);vmworst=max(summaries,key=lambda p:p['max_von_mises_MPa'])
    strength=decide(numerical_valid,worst['max_utilization'],max(motor_rotations+[p['body_rotation_rad'] for p in summaries]),
      max(p['elastic_displacement_span_fraction'] for p in summaries),sign*TORQUE_NMM/1000)
    result=dict(profile=PROFILE,input_torque_Nm=sign*TORQUE_NMM/1000,
       model_sha256=digest(model),quotient_certificate=quotient_certificate,
       displacement_scope='Minimum rigid-coordinate representative at the nominal seated configuration; free-mode displacement is not unique',
       stress_scope=f'All {len(meshes)} deformable solids selected by body_scope; typed129 selects printed bodies only. Element-constant C3D4 stress throughout each mesh. Rigid intermediaries, logical inserts and external fixtures have no stress fields.',
       numerical_valid=numerical_valid,status=strength['status'],strength_decision=strength,
       discrete_HC05_score=strength['score'],
       worst_utilization=worst,highest_von_mises=vmworst,parts=summaries,gear_normal_forces=gear_forces,
       checks=dict(interface_relative_residual=interface_res,rigid_equilibrium_relative_residual=rigid_res,
           energy_relative_error=float(energy_error),reaction_force_N=force_total.tolist(),reaction_moment_origin_Nmm=moment_total.tolist(),
           force_relative_error=float(force_error),moment_relative_error=float(moment_error),
           small_deformation_regime=linear_regime,max_motor_rotation_rad=max(motor_rotations)),elapsed_seconds=time.monotonic()-started)
    dump(out/'result.json',result);print('DONE',result['status'],result['discrete_HC05_score'],flush=True)

if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),int(sys.argv[4]))
