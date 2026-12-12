import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from partial_credit import unit,certificate,manufacturing_units,bearing_units,attach,validate
from execution import criterion_report
from registry import criteria_for_scope
from score_fixture import scored_rows

def measured(name='p'):
 return dict(instance_id=name,slice_summary={'slicing_succeeded':True},mesh_volume_relative_error=0.,bed_envelope_pass=True,bed_contact_area_mm2=10.,com_projection_in_contact_hull=True,layers_checked=10,unanchored_component_count=0,components_without_extrusion_count=0,unresolved_bridge_count=0,support_extrusion_filament_mm=0.,raft_extrusion_filament_mm=0.)
def printed(name='p'):return dict(instance_id=name,material='PLA',roles=['CUSTOM_PRINTED'])
def row(key,units,verdict='NO'):
 c=certificate(key,units,'1'*64)
 return dict(id=key,status='DECIDED',verdict=verdict,evidence={'internal':'fixture'},partial_credit=c,points=c['points'],points_bounds=c['points_bounds'],score_status='DECIDED' if c['points'] is not None else 'UNRESOLVED')
def support():
 d=dict(rotating=[dict(id='rot_'+n,instance=n,reference='base') for n in ('a','b')],stationary=['base'],bearings=[])
 j=dict(status='DECIDED',verdict='NO',evidence=dict(matrix={'bodies':['a','b','base'],'equalities':[],'unilateral_rows':[]},queries=[dict(id='rot_a',a='a',b='base',verdict='YES'),dict(id='rot_b',a='b',b='base',verdict='NO'),dict(id='stationary:base',a='base',b='ground',verdict='YES')],ring_ownership=[],rubbing_contacts=[]))
 return d,j
class PartialCredit(unittest.TestCase):
 def test_ten_of_thirteen(self):
  p=[printed(str(i)) for i in range(13)];ms=[measured(str(i)) for i in range(13)]
  for x in ms[-3:]:x['support_extrusion_filament_mm']=1
  c=certificate('MF-01',manufacturing_units(p,{'part_results':ms}),'1'*64)
  self.assertEqual((c['passed'],c['failed'],c['total']),(10,3,13));self.assertAlmostEqual(c['points'],100/13)
 def test_missing_unit_stays_denominator(self):
  c=certificate('MF-01',manufacturing_units([printed('a'),printed('b')],{'part_results':[measured('a')]}),'1'*64)
  self.assertEqual(c['points_bounds'],[5,10]);self.assertIsNone(c['points']);self.assertEqual(c['total'],2)
 def test_bridge_unknown_on_other_part_not_zeroed(self):
  a=measured('a');a['support_extrusion_filament_mm']=1;b=measured('b');b['unresolved_bridge_count']=2
  u=manufacturing_units([printed('a'),printed('b')],{'part_results':[a,b]});self.assertEqual([x['verdict'] for x in u],['NO',None])
 def test_known_failure_keeps_unknown_bridge_subcheck(self):
  m=measured();m.update(support_extrusion_filament_mm=1,unresolved_bridge_count=2);u=manufacturing_units([printed()],{'part_results':[m]})[0]
  self.assertEqual(u['verdict'],'NO');self.assertEqual(u['evidence']['unresolved_bridge_count'],2)
 def test_nonfinite_not_pass(self):
  for value in [float('inf'),-1,True]:
   m=measured();m['bed_contact_area_mm2']=value
   if value==float('inf'):
    with self.assertRaises(ValueError):manufacturing_units([printed()],{'part_results':[m]})
   else:self.assertIsNone(manufacturing_units([printed()],{'part_results':[m]})[0]['verdict'])
 def test_bad_mesh_or_slice_is_unknown(self):
  for kw in [dict(mesh_volume_relative_error=.02),dict(slice_summary={'slicing_succeeded':False})]:
   m=measured();m.update(kw);m['support_extrusion_filament_mm']=2
   self.assertIsNone(manufacturing_units([printed()],{'part_results':[m]})[0]['verdict'])
 def test_wrong_material_no(self):
  p=printed();p['material']='ABS';self.assertEqual(manufacturing_units([p],{})[0]['verdict'],'NO')
 def test_no_printed_parts_vacuous(self):self.assertEqual(certificate('MF-01',[],'1'*64)['points'],10)
 def test_empty_rotating_never_full_credit(self):
  with self.assertRaises(ValueError):certificate('FR-02',[],'1'*64)
 def test_duplicate_and_unexpected_manufacturing(self):
  for p,ms in [([printed(),printed()],[measured()]),([printed()],[measured(),measured()]),([printed()],[measured('other')])]:
   with self.assertRaises(ValueError):manufacturing_units(p,{'part_results':ms})
 def test_stationary_excluded(self):
  d,j=support();u=bearing_units(d,j);self.assertEqual(len(u),2);self.assertEqual(certificate('FR-02',u,'1'*64)['points'],4.5)
 def test_two_of_fifteen(self):
  u=[unit(str(i),'YES' if i<2 else 'NO',query='test') for i in range(15)]
  self.assertEqual(certificate('FR-02',u,'1'*64)['points'],1.2)
 def test_duplicate_rotating_component_rejected(self):
  d,j=support();d['rotating'][1]['instance']='a'
  with self.assertRaises(ValueError):bearing_units(d,j)
 def test_missing_query_not_failed(self):
  d,j=support();j['evidence']['queries']=j['evidence']['queries'][1:];self.assertIsNone(bearing_units(d,j)[0]['verdict'])
 def test_wrong_reference_unknown(self):
  d,j=support();j['evidence']['queries'][0]['b']='other';self.assertIsNone(bearing_units(d,j)[0]['verdict'])
 def test_missing_network_unknown(self):
  d,j=support();j['evidence'].pop('matrix');self.assertTrue(all(x['verdict'] is None for x in bearing_units(d,j)))
 def test_unfinished_job_not_used(self):
  d,j=support();j['status']='EVALUATOR_ERROR';self.assertTrue(all(x['verdict'] is None for x in bearing_units(d,j)))
 def test_owned_ring_failure_no_extra_denominator(self):
  d,j=support();d['bearings']=[dict(inner_ring=dict(instance='inner',owner='a'),outer_ring=dict(instance='outer',owner='base'))]
  j['evidence']['ring_ownership']=[dict(id='ring:inner',a='inner',b='a',verdict='NO')]
  u=bearing_units(d,j);self.assertEqual(len(u),2);self.assertEqual(u[0]['verdict'],'NO')
 def test_missing_owned_ring_unknown(self):
  d,j=support();d['bearings']=[dict(inner_ring=dict(instance='inner',owner='a'),outer_ring=dict(instance='outer',owner='base'))]
  self.assertIsNone(bearing_units(d,j)[0]['verdict'])
 def test_same_occurrence_failure_retains_unknown_retention(self):
  d,j=support();d['bearings']=[dict(inner_ring=dict(instance='inner',owner='a'),outer_ring=dict(instance='outer',owner='base'))]
  j['evidence']['queries'][0]['verdict']='NO'
  j['evidence']['ring_ownership']=[dict(id='ring:inner',a='inner',b='a',verdict=None)]
  r=bearing_units(d,j)[0];self.assertEqual(r['verdict'],'NO');self.assertEqual(r['evidence']['unresolved_subchecks'],['ring:inner'])
  j['evidence']['queries'][0]['verdict']='YES';self.assertIsNone(bearing_units(d,j)[0]['verdict'])
 def test_wrong_binding_failure_does_not_decide_unknown_unit(self):
  d,j=support();d['bearings']=[dict(inner_ring=dict(instance='inner',owner='a'),outer_ring=dict(instance='outer',owner='base'))]
  j['evidence']['queries'][0]['verdict']='NO'
  j['evidence']['ring_ownership']=[dict(id='ring:inner',a='inner',b='wrong',verdict=None)]
  self.assertIsNone(bearing_units(d,j)[0]['verdict'])
 def test_incident_rubbing_fails_only_affected_component(self):
  d,j=support();j['evidence']['rubbing_contacts']=[dict(faces=['a:Face1','base:Face2'])]
  self.assertEqual(bearing_units(d,j)[0]['verdict'],'NO')
 def test_unrelated_rubbing_not_global_zero(self):
  d,j=support();j['evidence']['rubbing_contacts']=[dict(faces=['b:Face1','base:Face2'])]
  self.assertEqual(bearing_units(d,j)[0]['verdict'],'YES')
 def test_forged_arithmetic_rejected(self):
  for field,value in [('points',9),('total',1),('passed',2),('expected_instances',['x'])]:
   r=row('FR-02',[unit('a','YES',x=1),unit('b','NO',x=2)]);r['partial_credit'][field]=value
   with self.assertRaises(ValueError):validate(r)
 def test_forged_top_level_points_rejected(self):
  r=row('FR-02',[unit('a','YES',x=1),unit('b','NO',x=2)]);r['points']=9
  with self.assertRaises(ValueError):validate(r)
 def test_claim_full_feasibility_contradicts_failure(self):
  r=row('FR-02',[unit('a','NO',x=1)],'YES')
  with self.assertRaises(ValueError):validate(r)
 def rows(self,scope):return scored_rows([dict(id=k,status='DECIDED',verdict='YES',points=v['weight'],evidence={'test':'fixture'}) for k,v in criteria_for_scope(scope).items()])
 def test_complete_partial_score_not_feasible(self):
  for scope,maximum in [('benchmark',100),('benchmark_no_torque',93.8)]:
   rs=self.rows(scope);rs=[r for r in rs if r['id']!='FR-02']+[row('FR-02',[unit('a','YES',x=1),unit('b','NO',x=2)])]
   report=criterion_report(rs,scope);self.assertEqual(report['status'],'COMPLETE');self.assertAlmostEqual(report['score'],maximum-4.5);self.assertFalse(report['feasible'])
 def test_unknown_partial_blocks_total_keeps_bounds(self):
  rs=self.rows('benchmark');r=row('MF-01',[unit('a','YES',x=1),unit('b',None,x=2)],'YES');rs=[x for x in rs if x['id']!='MF-01']+[r]
  self.assertIsNone(criterion_report(rs)['score']);self.assertEqual(r['points_bounds'],[5,10])
 def test_missing_certificate_rejected(self):
  rs=self.rows('benchmark');next(r for r in rs if r['id']=='MF-01').pop('partial_credit');self.assertIsNone(criterion_report(rs)['score'])
 def test_attach_does_not_replace_full_feasibility(self):
  d,j=support();r=attach(dict(id='FR-02',status='DECIDED',verdict='NO',evidence={'reason':'global'}),{'documents':{'rotational_support.json':d}},{'bearing_support':j})
  self.assertEqual(r['verdict'],'NO');self.assertEqual(r['points'],4.5)
if __name__=='__main__':unittest.main()
