"""Analytic, independent-solver and condensation checks before sample scoring."""
import sys,json,itertools,subprocess,os
from pathlib import Path
import numpy as np
from scipy.spatial import Delaunay
from scipy.sparse.linalg import spsolve
from scipy import sparse,linalg
from config import RUNTIME,LEGACY,MATERIALS
from fem import stiffness,stress,rigid,projector,local_response,spd_mumps,valid_response
from ports import integrate
from criteria import decide
sys.path.insert(0,str(LEGACY/'helpers'))
from fast_fem import parse_dat

def run(out):
    out.mkdir(parents=True,exist_ok=True);checks=[]
    xyz=np.array(list(itertools.product((0.,1.),repeat=3)));tet=Delaunay(xyz).simplices.copy()
    for t in tet:
        if np.linalg.det((xyz[t[1:]]-xyz[t[0]]).T)<0:t[0],t[1]=t[1],t[0]
    K,kernel=stiffness(xyz,tet,2000.,.35)
    strain=.001;u=(xyz*np.array([strain,-.35*strain,-.35*strain])).ravel()
    s,p,vm=stress(kernel,u);expected=np.tile([2.,0,0,0,0,0],(len(tet),1))
    error=float(np.max(abs(s-expected)));assert error<1e-11
    checks.append(dict(test='constant_strain_3D_patch',max_stress_error_MPa=error,status='PASS'))
    Z=rigid(xyz,xyz.mean(axis=0));error=float(np.max(abs(K@Z)));assert error<1e-10
    Q=projector(xyz,np.ones(len(xyz)),[.3,.2,.1]);error2=float(np.max(abs(Q@rigid(xyz,[.3,.2,.1])-np.eye(6))));assert error2<1e-12
    checks.append(dict(test='six_rigid_modes_and_work_conjugate_projection',stiffness_residual=error,projection_error=error2,status='PASS'))
    surface=np.array([[0.,0.,0.],[1.,0.,0.],[1.,1.,0.],[0.,1.,0.]])
    mesh=dict(arrays=(surface,np.array([[0,1,2],[0,2,3]]),None,None,np.array([1,1])),bound=[dict(mesh_entity=1)])
    point=np.array([.3,.4,.2]);cols,P,area=integrate(mesh,dict(body='test',faces=[1],axial_range_mm=[.2,.8],axis=[1,0,0]),point)
    assert abs(area-.6)<1e-12
    wrench=np.array([.4,.5,.6,.07,.08,.09]);nodal=np.zeros(12);nodal[cols]=P.T@wrench
    forces=nodal.reshape(-1,3);resultant=np.r_[forces.sum(axis=0),np.cross(surface-point,forces).sum(axis=0)/10]
    err=float(np.max(abs(resultant-wrench)));assert err<1e-12
    _,_,area2=integrate(mesh,dict(body='test',faces=[1],footprint_xy=[[[.1,.1],[.9,.1],[.1,.9]]],expected_area_mm2=.32),point)
    assert abs(area2-.32)<1e-12
    vertical=surface.copy();vertical[:,2]=vertical[:,1];vertical[:,1]=0
    mesh2=dict(mesh,arrays=(vertical,mesh['arrays'][1],None,None,np.array([1,1])))
    _,_,area3=integrate(mesh2,dict(body='test',faces=[1],radial_band=dict(axis_xy_mm=[0,0],radii_mm=[.2,.8],axial_range_mm=[0,1])),point)
    assert abs(area3-.6)<1e-12
    checks.append(dict(test='exact_clipped_patch_area_and_force_moment_conservation',axial_area_mm2=area,footprint_area_mm2=area2,radial_area_mm2=area3,max_wrench_error=err,status='PASS'))
    fixed=(np.flatnonzero(xyz[:,0]==0)[:,None]*3+np.arange(3)).ravel();free=np.setdiff1d(np.arange(xyz.size),fixed)
    load=np.zeros(xyz.size);load[np.flatnonzero(xyz[:,0]==1)*3+1]=.25
    u=np.zeros(xyz.size);u[free]=spsolve(K[free][:,free],load[free]);s,p,vm=stress(kernel,u)
    mu=spd_mumps(K[free][:,free],load[free,None]).ravel();me=float(np.linalg.norm(mu-u[free])/np.linalg.norm(u[free]))
    assert me<1e-10
    checks.append(dict(test='MUMPS_symmetric_SPD_vs_SciPy',relative_displacement_error=me,status='PASS'))
    text='*NODE,NSET=ALLN\n'+''.join(f'{i+1},{x},{y},{z}\n' for i,(x,y,z) in enumerate(xyz))
    text+='*ELEMENT,TYPE=C3D4,ELSET=ALLE\n'+''.join(str(i+1)+','+','.join(str(n+1) for n in t)+'\n' for i,t in enumerate(tet))
    text+='*MATERIAL,NAME=PLA\n*ELASTIC\n2000.,.35\n*SOLID SECTION,ELSET=ALLE,MATERIAL=PLA\n'
    text+='*BOUNDARY\n'+''.join(f'{i+1},1,3\n' for i in np.flatnonzero(xyz[:,0]==0))
    text+='*STEP\n*STATIC\n*CLOAD\n'+''.join(f'{i+1},2,.25\n' for i in np.flatnonzero(xyz[:,0]==1))
    text+='*NODE PRINT,NSET=ALLN\nU\n*EL PRINT,ELSET=ALLE\nS\n*END STEP\n'
    (out/'reference.inp').write_text(text)
    with (out/'ccx.log').open('w') as log:
        subprocess.run([str(RUNTIME/'AppRun'),'ccx','-i','reference'],cwd=out.resolve(),
          env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1'),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=60)
    groups=parse_dat(out/'reference.dat');cu=groups['displacement'][0][:,1:].ravel();cs=groups['stress'][0][:,2:]
    ue=float(np.linalg.norm(cu-u)/np.linalg.norm(u));se=float(np.linalg.norm(cs-s)/np.linalg.norm(s))
    assert ue<2e-6 and se<2e-6,(ue,se)
    checks.append(dict(test='independent_CalculiX_C3D4_cube_bending',relative_displacement_error=ue,relative_stress_error=se,status='PASS'))
    # Two cubes, one fixed, tied by area-mean six-DOF interface. Compare exact
    # domain condensation to a separate monolithic nodal saddle-point solve.
    right=np.flatnonzero(xyz[:,0]==1);left=np.flatnonzero(xyz[:,0]==0)
    C1=np.zeros((6,xyz.size));C2=C1.copy();C1[:,(right[:,None]*3+np.arange(3)).ravel()]=projector(xyz[right],np.ones(4),[1,.5,.5])
    xyz2=xyz+[1,0,0];C2[:,(left[:,None]*3+np.arange(3)).ravel()]=-projector(xyz2[left],np.ones(4),[1,.5,.5])
    x1,z1,s1,g1,k1,_=local_response(xyz,tet,MATERIALS['PLA'],sparse.csr_matrix(C1),fixed)
    x2,z2,s2,g2,k2,_=local_response(xyz2,tet,MATERIALS['PLA'],sparse.csr_matrix(C2),np.array([],int))
    assert valid_response(xyz2,k2,sparse.csr_matrix(C2),np.array([],int),x2,z2)
    broken=x2.copy();broken[0,0]+=.01
    assert not valid_response(xyz2,k2,sparse.csr_matrix(C2),np.array([],int),broken,z2)
    checks.append(dict(test='cached_response_requires_current_matrix_equilibrium_and_gauge',status='PASS'))
    gauge=np.linalg.qr(z2,mode='reduced')[0].T
    augmented=sparse.bmat([[k2,sparse.csc_matrix(gauge.T)],[sparse.csc_matrix(gauge),None]],format='csc')
    mx=spd_mumps(augmented,np.r_[C2.T,np.zeros((6,6))],posdef=False)[:xyz2.size]
    me=float(np.linalg.norm(mx-x2)/np.linalg.norm(x2));assert me<1e-10,dict(relative_error=me,response_norm=float(np.linalg.norm(x2)),mumps_valid=valid_response(xyz2,k2,sparse.csr_matrix(C2),np.array([],int),mx,z2))
    checks.append(dict(test='MUMPS_indefinite_free_body_gauge_vs_SciPy',relative_response_error=me,status='PASS'))
    F=np.array([0.,1.,0.,0.,0.,0.]);G=g2;S=s1+s2
    sol=linalg.solve(np.block([[S,-G],[-G.T,np.zeros((6,6))]]),np.r_[np.zeros(6),-F],assume_a='sym')
    uc=np.r_[-x1@sol[:6],-x2@sol[:6]+z2@sol[6:]]
    # Load conjugate to the second cube rigid gauge; same physical nodal force.
    f2=projector(xyz2,np.ones(8),xyz2.mean(axis=0)).T@F
    # f2 is orthogonal to elastic gauge directions, so K+ f2 = 0.
    KM=sparse.block_diag((k1,k2)).toarray();CM=np.concatenate((C1,C2),axis=1);freem=np.setdiff1d(np.arange(48),fixed)
    mm=np.block([[KM[np.ix_(freem,freem)],CM[:,freem].T],[CM[:,freem],np.zeros((6,6))]])
    rhs=np.r_[np.r_[np.zeros(24),f2][freem],np.zeros(6)];um=np.zeros(48);um[freem]=linalg.solve(mm,rhs,assume_a='sym')[:len(freem)]
    err=float(np.linalg.norm(uc-um)/np.linalg.norm(um));assert err<1e-9,err
    checks.append(dict(test='domain_condensation_vs_monolithic_two_body_FEM',relative_displacement_error=err,status='PASS'))
    failure=decide(True,2.,.101,.002,.119375)
    assert failure['status']=='FAIL' and failure['failure_demonstration']['within_linear_regime'] and not failure['full_load_within_linear_regime']
    nominal=decide(True,.8,.101,.002,.119375)
    assert nominal['status']=='PASS' and nominal['score']==8.77 and nominal['regime_warnings']
    assert not nominal['physical_strength_certified'] and nominal['deformation_limits_are_diagnostic_only']
    assert decide(False,2.,.01,.001,.119375)['score'] is None
    checks.append(dict(test='nominal_stress_score_retains_deformation_warnings_and_rejects_invalid_numerics',status='PASS'))
    (out/'tests.json').write_text(json.dumps(dict(status='PASS',tests=checks),indent=2)+'\n')
    print(json.dumps(checks,indent=2))
if __name__=='__main__':run(Path(sys.argv[1]))
