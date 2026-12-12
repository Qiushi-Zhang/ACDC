import unittest,copy
from protocol_v5 import preserve_job_origins,ProtocolError
class Origins(unittest.TestCase):
 def setUp(self):
  self.old=dict(package_sha256='a'*64,release={'release_id':'parent'},input_hashes={'input':'b'*64})
  self.first=dict(self.old,package_sha256='c'*64,release={'release_id':'original'})
  self.new=dict(self.old,package_sha256='d'*64,release={'release_id':'repair'})
  self.prior={'selective_provenance':{'job_origins':{'keep':self.first,'redo':self.old}}}
 def test_reused_original_version_exact(self):
  self.assertEqual(preserve_job_origins(self.prior,['keep','redo'],['redo'],self.old,self.new),{'keep':self.first,'redo':self.new})
 def test_changed_input_refused(self):
  self.prior['selective_provenance']['job_origins']['keep']['input_hashes']={}
  with self.assertRaises(ProtocolError):preserve_job_origins(self.prior,['keep','redo'],['redo'],self.old,self.new)
 def test_incomplete_origin_population_refused(self):
  del self.prior['selective_provenance']['job_origins']['keep']
  with self.assertRaises(ProtocolError):preserve_job_origins(self.prior,['keep','redo'],['redo'],self.old,self.new)
