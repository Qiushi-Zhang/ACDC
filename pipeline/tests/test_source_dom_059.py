import hashlib,unittest
from mechascent.release import imports
imports()
from supervisor.mcmaster_product import extract
class SupplierDOMTests(unittest.TestCase):
 def fixture(self,body=None):
  url='https://www.mcmaster.com/123A1/';request=dict(sku='123A1',source_url=url)
  raw=(body or '<div data-detail-container="true"><div class="_productDetailPartNumber_test">123A1</div><table><tr><td>Thread Size</td><td>M3 × 0.5 mm</td></tr><tr><td>Length</td><td>6 mm</td></tr><tr><td>Head</td><td></td></tr><tr class="row-indented"><td>Diameter</td><td>6 mm</td></tr><tr><td>Material</td><td>Alloy Steel</td></tr></table></div><table><tr><td>Length</td><td>99 mm</td></tr></table>').encode()
  return request,raw,dict(status='FETCHED',http_status=200,source_url=url,final_url=url,body_sha256=hashlib.sha256(raw).hexdigest())
 def test_stock_owned_cells_parent_heading_and_no_recommendation(self):
  r,b,e=self.fixture();p=extract(r,b,e);f={v['dimension']:v['value'] for v in p['facts']};self.assertEqual(f,dict(selected_variant=None,diameter=3,length=6,head_diameter=6,material='steel'))
 def test_wrong_final_stock_rejected(self):
  r,b,e=self.fixture();e['final_url']='https://www.mcmaster.com/123A2/'
  with self.assertRaises(ValueError):extract(r,b,e)
 def test_modified_bytes_rejected(self):
  r,b,e=self.fixture()
  with self.assertRaises(ValueError):extract(r,b+b'changed',e)
 def test_plain_page_link_not_product_identity(self):
  r,b,e=self.fixture('<a href="/123A1/">123A1</a><table><tr><td>Length</td><td>6 mm</td></tr></table>');self.assertIsNone(extract(r,b,e))
 def test_unsupported_value_not_inferred(self):
  r,b,e=self.fixture('<div data-detail-container="true"><div class="_productDetailPartNumber_test">123A1</div><table><tr><td>Length</td><td>about 6 mm</td></tr></table></div>');p=extract(r,b,e);self.assertEqual([f['dimension'] for f in p['facts']],['selected_variant'])
