import copy
import hashlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from catalog_stock_selections import expand_requests
from catalog_bearing_type import compare
import benchmark_catalog


def screw(n):
    return dict(id=n, head=dict(screw=n, shank_face=n+':Face1', head_face=n+':Face2', thread='M2'),
                thread=dict(screw_face=n+':Face1', screw_thread='M2'), driver=dict(drive_id='HEX_1P3'))


class Context(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.p=Path(self.t.name)
        self.product=dict(item_id='product', source_url='https://supplier.invalid/p', sku='p')
        self.write('purchase_unit_groups.json', dict(units=[dict(id='u', item_id='product',kind='screw',members=['s'])]))

    def write(self, name, value):
        (self.p/name).write_text(json.dumps(value))

    def request(self):
        return expand_requests(self.p,self.product)[0]

    def test_canonical_internal_context_no_stock_inference(self):
        self.write('structural_interfaces.json',dict(installed_screws=[screw('s')]))
        r=self.request();c=r['context']
        self.assertEqual(c['declared_installed_screws'][0]['declaration'],screw('s'))
        self.assertEqual(c['declared_screw_schedule'],[])
        self.assertEqual(r['request']['declared_selection'],dict(kind='screw',schedule_missing=True))
        self.assertEqual(c['input_sha256']['structural_interfaces.json'],hashlib.sha256((self.p/'structural_interfaces.json').read_bytes()).hexdigest())
        self.assertIn('NOT_SOURCE_EVIDENCE',c['authority'])

    def test_external_context(self):
        self.write('external_mounting.json',dict(groups=[dict(interfaces=dict(installed_screws=[screw('s')]))]))
        self.assertEqual(self.request()['context']['declared_installed_screws'][0]['source_path'],'external_mounting.json/groups/0')

    def test_ownership_filter(self):
        self.write('structural_interfaces.json',dict(installed_screws=[screw('s'),screw('unrelated')]))
        self.assertEqual(len(self.request()['context']['declared_installed_screws']),1)

    def test_duplicate_across_documents_rejected(self):
        self.write('structural_interfaces.json',dict(installed_screws=[screw('s')]))
        self.write('external_mounting.json',dict(groups=[dict(interfaces=dict(installed_screws=[screw('s')]))]))
        with self.assertRaisesRegex(ValueError,'Ambiguous'):self.request()

    def test_wrong_head_owner(self):
        x=screw('s');x['head']['screw']='another';self.write('structural_interfaces.json',dict(installed_screws=[x]))
        with self.assertRaisesRegex(ValueError,'ownership'):self.request()

    def test_wrong_face_owner(self):
        x=screw('s');x['thread']['screw_face']='another:Face1';self.write('structural_interfaces.json',dict(installed_screws=[x]))
        with self.assertRaisesRegex(ValueError,'ownership'):self.request()

    def test_optional_canonical_files_absent(self):
        self.assertEqual(self.request()['context']['declared_installed_screws'],[])

    def test_request_identity_unchanged_by_context(self):
        before=self.request()['request']
        self.write('structural_interfaces.json',dict(installed_screws=[screw('s')]))
        self.assertEqual(before,self.request()['request'])

    def test_no_file_escape(self):
        with tempfile.TemporaryDirectory() as t:
            q=Path(t)/'x';q.write_text('{}');(self.p/'structural_interfaces.json').symlink_to(q)
            with self.assertRaisesRegex(ValueError,'escapes'):self.request()

    def test_stock_schedule_kept_separate(self):
        (self.p/'screw_schedule.csv').write_text('instance_id,thread,stock_length_mm,finished_overall_length_mm\ns,M2,8,5\n')
        self.write('structural_interfaces.json',dict(installed_screws=[screw('s')]))
        r=self.request();self.assertEqual(r['request']['declared_selection']['declared_stock']['stock_length_mm'],'8')
        self.assertNotIn('finished_overall_length_mm',r['request']['declared_selection']['declared_stock'])


class Bearing(unittest.TestCase):
    def test_radial_does_not_disprove_subtype(self):self.assertEqual(compare('single_row_deep_groove','radial'),'UNRESOLVED')
    def test_same_subtype(self):self.assertEqual(compare('single_row_deep_groove','single_row_deep_groove'),'YES')
    def test_subtype_establishes_radial(self):self.assertEqual(compare('radial','single_row_deep_groove'),'YES')
    def test_distinct_specific_types(self):self.assertEqual(compare('single_row_deep_groove','crossed_roller'),'NO')
    def test_unknown_never_equal_pass(self):self.assertEqual(compare('unknown','unknown'),'UNRESOLVED')

    def consumer(self, bearing_type):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);cat=p/'catalog';cat.mkdir();source=p/'source';source.mkdir()
            row=dict(item_id='p',supplier='amazon',source_url='https://amazon.com/dp/X',sku='X',quantity='1',occurrence_ids='inner;outer')
            unit=dict(id='u',item_id='p',kind='bearing',members=['inner','outer'])
            for name,data in [('catalog',dict(products=[dict(item_id='p')])),('receipts',dict(records=[]))]:
                (cat/(name+'.json')).write_text(json.dumps(data))
            (cat/'complete.json').write_text(json.dumps(dict(status='COMPLETE',**{n+'_sha256':hashlib.sha256((cat/(n+'.json')).read_bytes()).hexdigest() for n in ['catalog','receipts']})))
            facts=dict(bore=4,od=7,width=2.5,bearing_type=bearing_type,material='steel',unit_mass_g=1)
            docs={'purchase_unit_groups.json':dict(units=[unit]),'purchase_bom.csv':[row],
                  'design_manifest.json':dict(instances=[dict(instance_id=n,material='steel',roles=['BEARING']) for n in unit['members']]),
                  'structural_interfaces.json':dict(installed_screws=[],nominal_inserts=[]),
                  'rotational_support.json':dict(bearings=[dict(type='single_row_deep_groove',inner_ring=dict(instance='inner'),outer_ring=dict(instance='outer'))])}
            parts=[dict(instance_id=n,turned_dimensions=dict(status='PASS',dimensions_mm=dict(bore=4,od=7,width=2.5))) for n in unit['members']]
            ctx=dict(source=source,output=p,documents=docs,catalog=cat,job_results=dict(inventory=dict(status='DECIDED',method='inventory',evidence=dict(parts=parts))))
            mocks={'procurement':types.SimpleNamespace(exact_url=lambda *a:True),
                   'purchase_inventory':types.SimpleNamespace(classify=lambda *a:dict(unresolved_native=[],units=[unit],coverage=unit['members'],problems=[],annotations=[])),
                   'purchased_part_result':types.SimpleNamespace(resolve=lambda *a:dict(status='IDENTIFIED',facts=facts,binding={})),
                   'execution':types.SimpleNamespace(write=lambda *a:None)}
            with patch.dict(sys.modules,mocks):return benchmark_catalog.evaluate(ctx,{})

    def test_consumer_broad_label_gap_no_false_failure(self):
        r=self.consumer('radial');self.assertIsNone(r['verdict']);self.assertEqual(r['evidence']['failures'],[])
        self.assertEqual(r['evidence']['gaps'][0]['required'],'single_row_deep_groove')

    def test_consumer_exact_pass(self):self.assertEqual(self.consumer('single_row_deep_groove')['verdict'],'YES')
    def test_consumer_distinct_specific_failure(self):self.assertEqual(self.consumer('crossed_roller')['verdict'],'NO')


if __name__=='__main__':unittest.main(verbosity=2)
