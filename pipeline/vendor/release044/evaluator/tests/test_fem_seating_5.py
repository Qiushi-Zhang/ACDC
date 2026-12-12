import copy,json,tempfile,unittest,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(R/'fem'),str(R/'engine'),str(R/'tests')]
from full_format import load_documents
from rigid_screen import screen
from fem_adapter import admission
import test_fem_integration as integration
from unittest.mock import patch
import integrated


def fixture():
    face=dict(type='Cylinder',Radius=1.,Axis=[0,0,1],Center=[0,0,0],center_mm=[0,0,0],bbox_mm=[[-1,-1,-1],[1,1,1]],cad_face=dict(area_mm2=12.56))
    parts={n:dict(material='steel',center_mm=[0,0,0],roles=roles,faces=[copy.deepcopy(face) for _ in range(4)]) for n,roles in
           [('base',[]),('out',[]),('rotor',['MOTOR_ROTOR']),('stator',['MOTOR_STATOR'])]}
    inserts=[dict(id='g'+str(i),face='base:Face'+str(i+1)) for i in range(4)]
    man=dict(axis=dict(origin_mm=[0,0,0],direction=[0,0,1]),ground_interface=dict(inserts=[x['id'] for x in inserts]),output_insert_seat_ids=['out:Face'+str(i+1) for i in range(4)])
    connections=[];stops=[]
    for a,b in [('rotor','out'),('stator','base')]:
        patches=[dict(body=n,faces=[1]) for n in (a,b)]
        connections.append(dict(id=a+'_seat',a=a,b=b,mechanism='interference_fit',frame=dict(origin_mm=[0,0,0],axis=[0,0,1]),patches=patches))
        stops.append(dict(id=a+'_stop',patches=patches,point_mm=[0,0,0]))
    return dict(parts=parts,validated_motor_pair=['rotor','stator'],documents=dict(design_manifest=man,structural_interfaces=dict(connections=connections,installed_screws=[],clamp_stacks=[],nominal_inserts=inserts)),gear_contacts={'1':[],'-1':[]}),stops


class Seating(unittest.TestCase):
    def test_supported_static_setup_in_both_signs(self):
        d,s=fixture()
        for sign in [-1,1]:
            r=screen(d,s,sign);self.assertEqual(r['status'],'READY');self.assertEqual(r['nullity'],0)
            self.assertIsNone(r['physical_strength_verdict'])
    def test_missing_torsional_path_is_not_fixed(self):
        d,s=fixture();d['documents']['structural_interfaces']['connections'].pop(0)
        r=screen(d,s,1);self.assertEqual(r['status'],'UNRESOLVED_RIGID_MODES');self.assertGreater(r['load_projection_on_null'],1)
        self.assertIsNone(r['physical_strength_verdict'])
    def test_unloaded_floating_body_is_ready_with_explicit_gauge(self):
        d,s=fixture();d['parts']['loose']=copy.deepcopy(d['parts']['base'])
        r=screen(d,s,1);self.assertEqual(r['nullity'],6);self.assertIn('loose',r['moving_bodies']);self.assertEqual(r['status'],'READY_WITH_UNLOADED_MODES')
    def test_plane_anchor_cannot_gain_cylindrical_restraint(self):
        d,s=fixture();d['parts']['out']['faces'][0]['type']='Plane'
        with self.assertRaisesRegex(ValueError,'Anchor'):screen(d,s,1)
    def test_zero_area_anchor_rejected(self):
        d,s=fixture();d['parts']['out']['faces'][3]['cad_face']['area_mm2']=0
        with self.assertRaises(ValueError):screen(d,s,1)
    def test_unknown_contact_does_not_gain_weld(self):
        d,s=fixture();d['documents']['structural_interfaces']['connections'][0]['mechanism']='assume_fixed'
        with self.assertRaisesRegex(ValueError,'No FEM joint adapter'):screen(d,s,1)
    def test_original_data_unchanged(self):
        d,s=fixture();before=copy.deepcopy((d,s));screen(d,s,1);self.assertEqual((d,s),before)
    def test_optional_extension_absence(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            for n in ['design_manifest','structural_interfaces','rotational_support','fit_table']:(p/(n+'.json')).write_text('{}')
            self.assertNotIn('contract_extensions',load_documents(p))
            (p/'contract_extensions.json').write_text('{broken')
            with self.assertRaises(json.JSONDecodeError):load_documents(p)
    def test_required_file_still_required(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(FileNotFoundError):load_documents(td)
    def test_operating_no_allows_only_fem_specific_screening(self):
        with tempfile.TemporaryDirectory() as td:
            c=integration.Integration().ctx(td);c['job_results']['bearing_support']['verdict']='NO'
            self.assertIsNotNone(admission(c)[0])
    def test_incomplete_support_geometry_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            c=integration.Integration().ctx(td);del c['job_results']['bearing_support']['evidence']['matrix']
            self.assertIsNone(admission(c)[0])
    def test_collision_early_no_still_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            c=integration.Integration().ctx(td);c['job_results']['bearing_support'].update(verdict='NO',evidence=dict(reason='Material interference'))
            self.assertIsNone(admission(c)[0])
    def test_unresolved_topology_cannot_mesh_or_award_strength(self):
        d,s=fixture();d['documents']['structural_interfaces']['connections'].pop(0)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td);(out/'cad').mkdir()
            (out/'cad/extraction.json').write_text(json.dumps(d));(out/'cad/shoulders.json').write_text(json.dumps(s))
            with patch.object(integrated,'verify',return_value=out),patch.object(integrated,'command') as command:
                integrated.run(dict(input_hashes={},code_binding={}),out)
            self.assertEqual([c.args[0] for c in command.call_args_list],['extract.py','shoulders.py'])
            result=json.loads((out/'result.json').read_text())
            self.assertEqual(result['status'],'UNRESOLVED_RIGID_MODES')
            self.assertIsNone(result['nominal_discrete_verdict']);self.assertIsNone(result['nominal_discrete_score'])
            self.assertFalse(result['mesh_executed']);self.assertFalse(result['solve_executed'])

if __name__=='__main__':unittest.main()
