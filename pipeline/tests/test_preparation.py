import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from mechascent.agent.preparation import TOOL, packet_prompt, preparation_result
from mechascent.config import ROOT
from mechascent.experiment import Experiment
from test_package import config
from test_final_handoff import FakeSandbox


class PreparationTests(unittest.TestCase):
    def test_entire_packet_and_mutation_detection(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'inputs';shutil.copytree(ROOT/'designer_packet',dest)
            prompt,hashes=packet_prompt(ROOT/'designer_packet',dest)
            for name in hashes:
                self.assertIn((dest/name).read_text(),prompt)
            self.assertGreaterEqual(len(hashes),15)
            self.assertIn('0/100',prompt)
            (dest/'submission_guide.txt').write_text('changed')
            with self.assertRaisesRegex(RuntimeError,'differs'):packet_prompt(ROOT/'designer_packet',dest)

    def test_gate_requires_all_acknowledgements_but_preserves_final_receipt(self):
        st={}
        for name,args in [('shell',{'command':'touch x'}),('web',{}),('compact',{}),('submit',{'final':False})]:
            self.assertEqual(preparation_result(name,args,st)['error'],'PREPARATION_REQUIRED')
        self.assertIsNone(preparation_result('submit',{'final':True},st))
        args={k:True for k in TOOL['parameters']['required']}
        bad=dict(args);bad['reviewed_complete_packet']='true'
        self.assertFalse(preparation_result(TOOL['name'],bad,st)['accepted'])
        self.assertFalse(st.get('submission_requirements_acknowledged',False))
        self.assertTrue(preparation_result(TOOL['name'],args,st)['accepted'])
        self.assertIsNone(preparation_result('shell',{},st))

    def test_actual_designer_dispatch_blocks_work_then_unlocks_and_finalizes_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);e=Experiment(config(),{},root/'run',root/'ledger',{'anthropic':'test','openai':'test'})
            prompts=[];executed=[]
            class Adapter:
                def __init__(self,provider,model,key,instructions,initial,tools,*rest):
                    prompts.append((instructions,initial,tools));self.history=[];self.last_compaction=None
                def count(self,*a):return 10,'fake'
                def payload(self,*a):return '/test',{}
                def accept(self,*a):pass
                def results(self,*a):pass
            class Sandbox(FakeSandbox):
                def call(self,name,args):executed.append((name,args));return {}
            args={k:True for k in TOOL['parameters']['required']}
            scripted=[('shell',{'command':'blocked'}), (TOOL['name'],args),
                      ('shell',{'command':'allowed'}), ('submit',{'final':True})]
            responses=[dict(metadata={'model':e.cfg['designer']['model']},usage={'input':10,'output':2},native={},stop='tool_use',
                            calls=[{'id':str(i),'name':name,'arguments':json.dumps(a)}]) for i,(name,a) in enumerate(scripted)]
            with patch('mechascent.agent.designer.EfficientAdapter',Adapter),patch('mechascent.agent.designer.Sandbox',Sandbox),patch('mechascent.agent.designer.Research'),patch.object(e.api,'request',side_effect=responses) as api:
                source,st=e.stage('D0','design',prior=[])
            self.assertEqual(st['status'],'SUBMITTED',st)
            self.assertEqual(api.call_count,4)
            self.assertNotIn(('shell',{'command':'blocked'}),executed)
            self.assertIn(('shell',{'command':'allowed'}),executed)
            self.assertTrue(st['submission_requirements_acknowledged'])
            self.assertTrue(source.is_dir())
            instructions,initial,tools=prompts[0]
            self.assertIn('0/100',instructions)
            self.assertIn('BEGIN /inputs/design_manifest.full.schema.json',initial)
            self.assertIn('BEGIN /inputs/REQUIRED_SUBMISSION_REVIEW_V1.txt',initial)
            self.assertIn(TOOL['name'],[t['name'] for t in tools])
            evidence=json.loads((root/'run/private/D0/tool-0001.json').read_text())
            self.assertFalse(evidence['result']['tool_executed'])

if __name__=='__main__':unittest.main()
