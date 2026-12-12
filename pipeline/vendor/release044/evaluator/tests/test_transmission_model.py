import sys,unittest,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from transmission_model import solve,phase_average_inertia

def fixture():
    names=['input','intermediate','output','planet1','planet2','ring']
    eq=[]
    for i,n in enumerate(names):
        for dof in range(6 if n=='ring' else 5):
            r=[0.]*(6*len(names));r[6*i+dof]=1;eq.append(r)
    matrix=dict(bodies=names,length_scale_mm=1.,equalities=eq,unilateral_rows=[])
    stages=[dict(stage=1,sun='input',ring='ring',carrier='intermediate',planets=['planet1'],teeth=dict(sun=15,planet=15,ring=45)),
            dict(stage=2,sun='intermediate',ring='ring',carrier='output',planets=['planet2'],teeth=dict(sun=18,planet=18,ring=54))]
    return matrix,stages

class TransmissionTests(unittest.TestCase):
    def test_ratio_from_counts(self):
        m,s=fixture();r=solve(m,s,'output','input')
        self.assertTrue(r['unique']);self.assertTrue(r['exact_16_to_1'])
        self.assertAlmostEqual(r['instantaneous_body_twists']['planet1']['omega_rad_s'][2],-8.)
    def test_wrong_ratio(self):
        m,s=fixture();s[0]['teeth']['ring']=60
        r=solve(m,s,'output','input');self.assertFalse(r['exact_16_to_1'])
        self.assertAlmostEqual(r['input_output_ratio_interval'][0],20)
    def test_jammed_output(self):
        m,s=fixture();row=[0.]*36;row[17]=1;m['equalities'].append(row)
        self.assertEqual(solve(m,s,'output','input')['status'],'PHYSICAL_NO')
    def test_free_reaction_member_is_not_silently_grounded(self):
        m,s=fixture();m['equalities'].pop()
        r=solve(m,s,'output','input');self.assertFalse(r['unique']);self.assertFalse(r['exact_16_to_1'])
    def test_free_translation_not_hidden_by_angular_ratio(self):
        m,s=fixture();m['equalities'].pop(0)
        r=solve(m,s,'output','input');self.assertTrue(r['exact_16_to_1']);self.assertFalse(r['unique'])
        self.assertTrue(r['unique_input_ratio']);self.assertTrue(r['unique_angular_rates'])
    def test_axial_float_does_not_change_angular_transmission(self):
        m,s=fixture();m['equalities'].pop(2)
        r=solve(m,s,'output','input')
        self.assertFalse(r['unique']);self.assertTrue(r['unique_input_ratio']);self.assertTrue(r['unique_angular_rates'])
        self.assertEqual([(x['body'],x['component']) for x in r['free_motion']],[('input','vz')])
    def test_body_names_do_not_select_topology(self):
        m,s=fixture();ren={n:'renamed_'+str(i) for i,n in enumerate(m['bodies'])};m['bodies']=[ren[n] for n in m['bodies']]
        for stage in s:
            for k in ['sun','ring','carrier']:stage[k]=ren[stage[k]]
            stage['planets']=[ren[n] for n in stage['planets']]
        self.assertTrue(solve(m,s,ren['output'],ren['input'])['exact_16_to_1'])
    def test_phase_average_not_current_phase(self):
        j=phase_average_inertia(2,3,[11,0],[10,0],[0,0],-2,4)
        self.assertAlmostEqual(j,(3*4+2*(16*100+4))/1e9)
    def test_rigid_rotation_retains_cross_term(self):
        self.assertAlmostEqual(phase_average_inertia(2,3,[11,0],[10,0],[0,0],4,4),(3+2*121)*16/1e9)
    def test_negative_mass_rejected(self):
        with self.assertRaises(ValueError):phase_average_inertia(-1,1,[0,0],[0,0],[0,0],1,0)

if __name__=='__main__':unittest.main()
