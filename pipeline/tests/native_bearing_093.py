"""Run with the pinned numerical runtime: python tests/native_bearing_093.py.

Synthetic annular CAD descriptors exercise geometry rejection independently of
saved benchmark designs. Full STEP/mesh/solver acceptance is a separate replay.
"""
import copy, math, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vendor/release044/evaluator/fem'))
from bearing_interfaces import finite_pair,coverage

def fixture():
    def part(radii):
        return dict(roles=['BEARING'],faces=[dict(type='Cylinder',Axis=[0,0,1],Center=[2,3,0],angular_span_rad=2*math.pi,bbox_mm=[[2-r,3-r,-2],[2+r,3+r,2]],Radius=r,cad_face={'area_mm2':2*math.pi*r*4},face=i+1) for i,r in enumerate(radii)])
    c=dict(id='bearing',a='inner',b='outer',mechanism='rolling_bearing',free_dofs=['rx','ry','rz'],frame={'origin_mm':[2,3,0]},patches=[])
    b=dict(bearing_id='unit',type='single_row_deep_groove',inner_ring={'instance':'inner'},outer_ring={'instance':'outer'},axis={'direction':[0,0,1],'origin_mm':[2,3,0]})
    d=dict(parts={'inner':part([2,3]),'outer':part([3.5,5])},documents={'rotational_support':{'bearings':[b]},'structural_interfaces':{'connections':[c],'installed_screws':[]}})
    return d,c

class BearingPorts(unittest.TestCase):
    def test_facing_surfaces_and_area(self):
        d,c=fixture();p,point=finite_pair(d,c)
        self.assertEqual([x['faces'] for x in p],[[2],[1]])
        self.assertEqual(point,[2,3,0]);self.assertAlmostEqual(p[0]['expected_area_mm2'],24*math.pi)
    def test_reversed_connection_preserves_surfaces(self):
        d,c=fixture();c['a'],c['b']=c['b'],c['a'];p,_=finite_pair(d,c)
        self.assertEqual([(q['body'],q['faces']) for q in p],[('outer',[1]),('inner',[2])])
    def test_incomplete_geometry_is_error(self):
        for fault in ('axis','center','partial','area','step','no_gap','span','role','record','duplicate','freedom'):
            with self.subTest(fault=fault):
                d,c=fixture();f=d['parts']['inner']['faces'][1]
                if fault=='axis':f['Axis']=[1,0,0]
                elif fault=='center':f['Center'][0]+=1
                elif fault=='partial':f['angular_span_rad']=math.pi
                elif fault=='area':f['cad_face']['area_mm2']*=.9
                elif fault=='step':d['parts']['inner']['faces'].append(copy.deepcopy(f))
                elif fault=='no_gap':d['parts']['outer']=copy.deepcopy(d['parts']['inner'])
                elif fault=='span':f['bbox_mm'][1][2]+=1
                elif fault=='role':d['parts']['inner']['roles']=[]
                elif fault=='record':d['documents']['rotational_support']['bearings']=[]
                elif fault=='duplicate':d['documents']['rotational_support']['bearings']*=2
                elif fault=='freedom':c['free_dofs']=['tz']
                with self.assertRaises(ValueError):finite_pair(d,c)
    def test_legacy_spin_declaration_same_law(self):
        d,c=fixture();old=finite_pair(d,c);c['free_dofs']=['rz']
        self.assertEqual(finite_pair(d,c),old)
    def test_axis_origin_and_sign_are_coordinate_choices(self):
        d,c=fixture();old=finite_pair(d,c)
        d['documents']['rotational_support']['bearings'][0]['axis']['origin_mm'][2]=100
        d['documents']['rotational_support']['bearings'][0]['axis']['direction']=[0,0,-1]
        c['frame']['origin_mm'][2]=-37
        self.assertEqual(finite_pair(d,c),old)
    def test_missing_second_patch_pair_is_error(self):
        d,c=fixture();p,_=finite_pair(d,c);c['patches']=p+p
        q=dict(id='bearing_0',patches=p,directions=[[1,0,0,0,0,0]],kind='ideal_deep_groove_internal_translation')
        with self.assertRaisesRegex(ValueError,'no complete FEM transfer'):coverage(d,[q])
    def test_centered_rings_of_different_width_use_overlap(self):
        d,c=fixture()
        for f in d['parts']['outer']['faces']:
            f['bbox_mm'][0][2]=-1;f['bbox_mm'][1][2]=1
            f['cad_face']['area_mm2']=4*math.pi*f['Radius']
        p,point=finite_pair(d,c)
        self.assertEqual([q['axial_range_mm'] for q in p],[[-1,1],[-1,1]])
        self.assertAlmostEqual(p[0]['expected_area_mm2'],12*math.pi)
        self.assertEqual(point,[2,3,0])
    def test_dropped_transfer_is_error(self):
        d,c=fixture()
        with self.assertRaisesRegex(ValueError,'no complete FEM transfer'):coverage(d,[])
    def test_inventory_binding(self):
        d,c=fixture();p,_=finite_pair(d,c);q=dict(id='bearing_0',patches=p,directions=[[1,0,0,0,0,0],[0,1,0,0,0,0],[0,0,1,0,0,0]],kind='ideal_deep_groove_internal_translation')
        self.assertEqual(coverage(d,[q])['bearing_ids'],['unit'])
        d['documents']['structural_interfaces']['connections']=[]
        with self.assertRaisesRegex(ValueError,'inventory'):coverage(d,[q])
    def test_insert_is_not_a_second_screw(self):
        d,c=fixture();d['documents']['rotational_support']['bearings']=[]
        s=d['documents']['structural_interfaces'];s['connections']=[dict(id='joint',mechanism='bolted',hardware=['screw','insert'])];s['installed_screws']=[dict(id='screw',insert_id='insert')]
        q=[dict(id=k+'_screw',directions=[[1,0,0,0,0,0]]) for k in ['thread','head']]
        self.assertEqual(coverage(d,q)['status'],'COMPLETE')
        s['connections'][0]['hardware']=['screw']
        self.assertEqual(coverage(d,q)['status'],'COMPLETE')
        with self.assertRaises(ValueError):coverage(d,q[:1])
        s['connections'][0]['hardware'].append('unbound')
        with self.assertRaises(ValueError):coverage(d,q)

if __name__=='__main__':unittest.main()
