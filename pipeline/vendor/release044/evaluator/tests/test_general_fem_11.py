import copy,json,tempfile,unittest,sys,itertools
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path[:0]=[str(R/'fem'),str(R/'tests'),str(R/'engine')]
import numpy as np
from scipy import sparse,linalg
from scipy.spatial import Delaunay
from scipy.spatial.transform import Rotation
from general_model import (for_experiment,default_proposal,validate_proposal,complete,
    digest,directions,frame_from_axis,parse_proposal,measured_problem,RULES)
from quotient import solve,split_modes,LoadedMechanism
from fem import local_response,stiffness,stress
from assemble import compile_object
from test_fem_seating_5 import fixture
from fem_adapter import admission,conditional_admission
from test_assembly_failure_policy_9 import context


def problem():
    d,s=fixture();return for_experiment(d,s,1)[0]


def reference_case(seed=0):
    """Unseen rotated two-elastic-body assembly with a rigid torque driver.

    Sliding connection leaves an UNLOADED axial translation. Compare to an
    independently assembled monolithic nodal FEM using a different gauge.
    """
    rng=np.random.default_rng(seed);rot=Rotation.random(random_state=rng).as_matrix()
    shift=rng.uniform(-10,10,3)
    xyz=np.array(list(itertools.product((0.,1.),repeat=3)))
    tets=Delaunay(xyz).simplices.copy()
    left=np.array([[0,1,3],[0,3,2]]);right=left+4
    triangles=np.r_[left,right];tags=np.r_[np.ones(2,int),np.ones(2,int)*2]
    parts={};meshes={}
    for n,offset in [('a',0),('b',1)]:
        pts=(xyz+[offset,0,0])@rot.T+shift
        faces=[dict(type='Plane',cad_face=dict(area_mm2=1.))]*2
        parts[n]=dict(material='PLA',center_mm=pts.mean(axis=0).tolist(),faces=faces,roles=[])
        meshes[n]=dict(arrays=(pts,triangles,tets,np.ones(len(tets))/len(tets),tags),bound=[dict(mesh_entity=1),dict(mesh_entity=2)])
    parts['driver']=dict(material='steel',center_mm=((np.array([2.,.5,.5])@rot.T)+shift).tolist(),faces=[],roles=[])
    axis=rot[:,0];frame=frame_from_axis(axis)
    cs=[]
    for identity,rule,patches,point in [
        ('slide','seated_no_creep_sliding_cylinder',[dict(body='a',faces=[2]),dict(body='b',faces=[1])],[1,.5,.5]),
        ('driver_joint','nominal_bonded_thread_engagement',[dict(body='b',faces=[2]),dict(body='driver',faces=[])],[2,.5,.5])]:
        cs.append(dict(id=identity,kind=rule,patches=patches,point_mm=(np.array(point)@rot.T+shift).tolist(),frame=frame,directions=directions(rule,frame).tolist()))
    load=np.r_[np.zeros(3),axis*.1]
    p=measured_problem(parts,cs,['a:Face1'],{'driver':load.tolist()},['driver'],{'fixture_seed':seed},1)
    model=validate_proposal(p,default_proposal(p))
    C,fixed,_,_=compile_object({'parts':parts},model,meshes)
    m=len(cs[0]['directions'])+len(cs[1]['directions']);S=np.zeros((m,m));gram=np.zeros((m,m));gs=[];responses={};Ks=[];Cs=[];load_nodes=[];sizes=[]
    F=[]
    for n in parts:
        c=C[n];gram+=(c@c.T).toarray()
        if n=='driver':X=np.zeros((6,m));Z=np.eye(6);s=np.zeros((m,m));g=c.toarray();K=np.zeros((6,6));f=load
        else:
            mesh=meshes[n];pts=mesh['arrays'][0]
            X,Z,s,g,K,_=local_response(pts,tets,{'E':2000.,'nu':.35},c,fixed[n]);K=K.toarray();f=np.zeros(len(pts)*3)
        S+=s;gs.append(g);responses[n]=(X,Z);F.extend(load if n=='driver' else np.zeros(Z.shape[1]));Ks.append(K);Cs.append(c.toarray());load_nodes.extend(f);sizes.append(K.shape[0])
    G=np.concatenate(gs,axis=1);lam,q,Zfree,cert=solve(S,G,np.array(F),gram)
    assert cert['nullity']==1 and cert['physical_constraints_added']==0
    uc=[];i=0
    for n in parts:
        X,Z=responses[n];uc.extend(-X@lam+Z@q[i:i+Z.shape[1]]);i+=Z.shape[1]
    uc=np.asarray(uc)
    # Independent solver: all nodal DOFs, no domain condensation. Pin the
    # driver's axial coordinate as a gauge; its solved reaction must be zero.
    KM=linalg.block_diag(*Ks);CM=np.concatenate(Cs,axis=1)
    gauge=np.zeros(KM.shape[0]);gauge[-6:-3]=axis
    CM=np.vstack((CM,gauge));free=np.setdiff1d(np.arange(len(uc)),fixed['a'])
    M=np.block([[KM[np.ix_(free,free)],CM[:,free].T],[CM[:,free],np.zeros((len(CM),len(CM)))]])
    rhs=np.r_[np.asarray(load_nodes)[free],np.zeros(len(CM))]
    sol=linalg.solve(M,rhs,assume_a='sym');um=np.zeros_like(uc);um[free]=sol[:len(free)]
    assert abs(sol[-1])<1e-9
    errors=[];peaks=[];offset=0
    for n in ('a','b'):
        pts=meshes[n]['arrays'][0];_,kernel=stiffness(pts,tets,2000.,.35)
        sc,_,vm=stress(kernel,uc[offset:offset+pts.size]);sm,_,_=stress(kernel,um[offset:offset+pts.size])
        err=float(np.linalg.norm(sc-sm)/max(1e-12,np.linalg.norm(sm)));errors.append(err);peaks.append(float(vm.max()));offset+=pts.size
    assert max(errors)<1e-8,errors
    return dict(seed=seed,relative_stress_error=max(errors),peak_von_mises_MPa=max(peaks),
        artificial_gauge_reaction_N=float(abs(sol[-1])),quotient=cert,model_sha256=digest(model))


class ModelObject(unittest.TestCase):
    def test_round_trip_and_source_not_mutated(self):
        p=problem();old=copy.deepcopy(p);proposal=default_proposal(p);m=validate_proposal(p,json.loads(json.dumps(proposal)))
        self.assertEqual(p,old);self.assertEqual(m['policy']['nominal_mesh_mm'],.6);self.assertEqual(len(m['bodies']),4)
    def test_all_laws_arbitrary_local_frames(self):
        for seed in range(12):
            r=Rotation.random(random_state=seed).as_matrix()
            for rule,idx in RULES.items():
                d=directions(rule,r);self.assertEqual(d.shape,(len(idx),6));np.testing.assert_allclose(d@d.T,np.eye(len(idx)),atol=1e-12)
    def test_rules_preserve_intended_free_directions(self):
        axis=np.array([1.,2.,3.]);axis/=np.linalg.norm(axis);frame=frame_from_axis(axis)
        slide=np.r_[axis,[0.,0.,0.]];spin=np.r_[[0.,0.,0.],axis]
        np.testing.assert_allclose(directions('seated_no_creep_sliding_cylinder',frame)@slide,0,atol=1e-12)
        self.assertGreater(np.linalg.norm(directions('seated_no_creep_sliding_cylinder',frame)@spin),.99)
        np.testing.assert_allclose(directions('supplied_motor_revolute',frame)@spin,0,atol=1e-12)
        self.assertGreater(np.linalg.norm(directions('supplied_motor_revolute',frame)@slide),.99)
        for w in np.eye(3):np.testing.assert_allclose(directions('ideal_deep_groove_internal_translation',frame)@np.r_[np.zeros(3),w],0,atol=1e-12)
    def test_compressive_contact_sign_cannot_flip(self):
        d,_=fixture();frame=frame_from_axis([0,0,1]);rule='finite_flank_pitch_normal'
        c=dict(id='flank',kind=rule,frame=frame,directions=directions(rule,frame).tolist(),point_mm=[0,0,0],patches=[dict(body='base',faces=[1]),dict(body='out',faces=[1])])
        p=measured_problem(d['parts'],[c],[],{},['rotor','stator'],{},1);s=default_proposal(p);s['selections'][0]['frame']=frame_from_axis([0,0,-1])
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_wrong_policy_attribute_rejected(self):
        p=problem();s=default_proposal(p);s['nominal_mesh_mm']=2
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_extra_support_attribute_rejected(self):
        p=problem();s=default_proposal(p);s['anchors']=['rotor:Face1']
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_material_override_rejected(self):
        p=problem();s=default_proposal(p);s['materials']={'PLA':{'E':999999}}
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_joint_cannot_be_welded_by_agent(self):
        p=problem();s=default_proposal(p);s['selections'][0]['rule']='nominal_bonded_thread_engagement'
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_unsupported_physics_rejected(self):
        with self.assertRaises(ValueError):directions('nonlinear_friction',np.eye(3))
    def test_duplicate_connection_rejected(self):
        p=problem();s=default_proposal(p);s['selections'][-1]=s['selections'][0]
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_missing_connection_rejected(self):
        p=problem();s=default_proposal(p);s['selections'].pop()
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_stale_geometry_hash_rejected(self):
        p=problem();s=default_proposal(p);p['source_binding']['new']='changed'
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_wrong_evidence_rejected(self):
        p=problem();s=default_proposal(p);s['selections'][0]['evidence_sha256']='0'*64
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_invalid_frame_rejected(self):
        for r in [np.zeros((3,3)),np.diag([1,1,-1]),np.ones((3,3))*np.nan]:
            with self.assertRaises(ValueError):directions('supplied_motor_revolute',r)
    def test_motion_cannot_change_with_frame(self):
        p=problem();s=default_proposal(p);s['selections'][0]['frame']=frame_from_axis([1,0,0])
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_redundant_frame_spin_preserves_cylindrical_law(self):
        p=problem();s=default_proposal(p);s['selections'][0]['frame']=Rotation.from_rotvec([0,0,.7]).as_matrix().tolist()
        self.assertTrue(validate_proposal(p,s)['couplings'])
    def test_nonfinite_or_duplicate_json_rejected(self):
        for raw in ['{"x":NaN}','{"x":1,"x":2}','{"x":Infinity}']:
            with self.assertRaises(ValueError):parse_proposal(raw)
    def test_bounded_transport_success(self):
        p=problem();calls=[]
        def transport(req):calls.append(req);return json.dumps(default_proposal(p))
        with tempfile.TemporaryDirectory() as td:
            m=complete(p,transport,Path(td)/'call');self.assertEqual(len(calls),1);self.assertTrue((Path(td)/'call/model.json').exists());self.assertEqual(m['problem_sha256'],digest(p))
    def test_transport_cannot_mutate_fixed_policy_through_request(self):
        p=problem();before=copy.deepcopy(p)
        def transport(req):
            req['fixed']['policy']['nominal_mesh_mm']=9
            req['fixed']['anchors'].clear()
            req['connections'][0]['candidates'][0]['rule']='invented_weld'
            return json.dumps(default_proposal(p))
        with tempfile.TemporaryDirectory() as td:
            m=complete(p,transport,Path(td)/'call')
            self.assertEqual(p,before);self.assertEqual(m['policy']['nominal_mesh_mm'],.6);self.assertEqual(len(m['anchors']),8)
    def test_mutated_policy_problem_cannot_be_accepted(self):
        p=problem();p['policy']['nominal_mesh_mm']=2;s=default_proposal(p)
        with self.assertRaises(ValueError):validate_proposal(p,s)
    def test_rejected_transport_saved_without_retry(self):
        p=problem();calls=[]
        def transport(req):calls.append(req);return '{"invented_support":true}'
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):complete(p,transport,Path(td)/'call')
            self.assertEqual(len(calls),1);self.assertTrue((Path(td)/'call/error.json').exists());self.assertTrue((Path(td)/'call/response.txt').exists())
    def test_overlong_response_rejected(self):
        with self.assertRaises(ValueError):parse_proposal(' '*2000001)


class QuotientSolve(unittest.TestCase):
    def test_unique_equilibrium(self):
        lam,q,z,c=solve([[2]],[[1]],[3],[[1]])
        np.testing.assert_allclose(lam,[3]);np.testing.assert_allclose(q,[6]);self.assertEqual(c['nullity'],0)
    def test_unloaded_free_mode_no_artificial_reaction(self):
        lam,q,z,c=solve([[2]],[[1,0]],[3,0],[[1]])
        np.testing.assert_allclose(lam,[3]);np.testing.assert_allclose(q,[6,0]);self.assertEqual(c['nullity'],1);self.assertEqual(c['physical_constraints_added'],0)
    def test_loaded_free_mode_rejected(self):
        with self.assertRaises(LoadedMechanism):solve([[2]],[[1,0]],[3,1],[[1]])
    def test_redundant_constraints(self):
        a=np.array([1,2.]);gram=np.outer(a,a)
        lam,q,z,c=solve(2*gram,np.c_[a,[0,0]],[3,0],gram)
        np.testing.assert_allclose(a@lam,3);np.testing.assert_allclose(q,[6,0]);self.assertEqual(c['independent_constraints'],1)
    def test_rank_gray_zone_rejected(self):
        with self.assertRaises(ArithmeticError):split_modes([[1,0],[1,1e-9]],[1,0])
    def test_negative_compliance_rejected(self):
        with self.assertRaises(ArithmeticError):solve([[-2]],[[1]],[3],[[1]])
    def test_nonfinite_matrices_rejected(self):
        with self.assertRaises(ValueError):solve([[float('nan')]],[[1]],[1],[[1]])
    def test_unloaded_unconnected_body(self):
        lam,q,z,c=solve(np.empty((0,0)),np.empty((0,6)),np.zeros(6),np.empty((0,0)))
        self.assertEqual(c['nullity'],6);self.assertEqual(np.linalg.norm(q),0)
    def test_unsupported_elastic_mechanism_not_regularized(self):
        with self.assertRaises((ValueError,linalg.LinAlgError,linalg.LinAlgWarning)):solve([[0]],[[0]],[0],[[1]])
    def test_rotated_multi_body_fem_against_independent_monolithic(self):
        rows=[reference_case(seed) for seed in (127,313,509,811,1237,2029,4093,7919)]
        self.assertLess(max(r['relative_stress_error'] for r in rows),1e-8)
        self.assertLess(np.ptp([r['peak_von_mises_MPa'] for r in rows]),1e-8)


class ConditionalSeating(unittest.TestCase):
    def test_installation_failure_does_not_add_support_or_change_score(self):
        with tempfile.TemporaryDirectory() as td:
            c=context(td);p,g=conditional_admission(c);self.assertFalse(g);self.assertIsNotNone(p)
            self.assertTrue(admission(c)[1]);self.assertEqual(p['nominal_mesh_size_mm'],.6)
    def test_final_state_overlap_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            c=context(td);c['job_results']['assembly_state']['verdict']='NO';self.assertTrue(conditional_admission(c)[1])
    def test_missing_geometry_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            c=context(td);c['job_results']['bearing_support']['evidence']={};self.assertTrue(conditional_admission(c)[1])
    def test_tool_error_not_silently_bypassed(self):
        with tempfile.TemporaryDirectory() as td:
            c=context(td);c['job_results']['assembly_tools']['status']='EVALUATOR_ERROR';self.assertTrue(conditional_admission(c)[1])
    def test_local_retainer_proof_independent_of_global_support_no(self):
        from seated_contacts import authorized
        c=dict(id='clip',mechanism='keyed_snap_fit')
        p=dict(interpretation=dict(compliant_connections=[dict(connection='clip')]),prerequisites=[dict(method='bearing_support',status='DECIDED',verdict='NO',evidence=dict(form_closure=[dict(category='ENGINEERING',verdict='YES',evidence=dict(connection='clip'))]))])
        authorized(p,c)
        p['prerequisites'][0]['evidence']['form_closure'][0]['verdict']='NO'
        with self.assertRaises(ValueError):authorized(p,c)

if __name__=='__main__':unittest.main()
