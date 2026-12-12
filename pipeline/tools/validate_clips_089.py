"""Native geometry and error regressions; no provider calls or input edits."""
import sys,json
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1];sys.path[:0]=[str(P/'vendor/release044/evaluator/engine'),str(P/'vendor/baseline')]
import FreeCAD as A,Part
from form_closure import certificate
from tool_paths import endpoint_arrival
from outcomes import unavailable,guarded
V=A.Vector;results=[]
def check(name,result,verdict):
 assert result['verdict']==verdict,(name,result)
 results.append(dict(name=name,result=result));print(name,result['category'],result['verdict'],flush=True)
def fixture(key=False,bottom=True,rotate=False,block=False):
 ring=Part.makeCylinder(4.9,.6).cut(Part.makeCylinder(3.8,.6)).cut(Part.makeBox(6,.8,2,V(0,-.4,-.5)))
 owner=Part.makeCylinder(3.8,2.6,V(0,0,-1)).fuse(Part.makeCylinder(5,1,V(0,0,.6)))
 if bottom:owner=owner.fuse(Part.makeCylinder(5,1,V(0,0,-1)))
 if key:owner=owner.fuse(Part.makeBox(1.2,.8,.6,V(3.7,-.4,0)))
 owner=owner.removeSplitter();sh={'clip':ring,'owner':owner};c=dict(id='fixture',a='clip',b='owner',mechanism='split_ring_groove',frame=dict(axis=[0,0,1],origin_mm=[0,0,0]))
 if block:sh['obstacle']=Part.makeBox(12,12,1,V(-6,-6,-1.005))
 if rotate:
  place=A.Placement(V(13,-7,4),A.Rotation(V(0,0,1),V(1,2,3)))
  for s in sh.values():s.Placement=place
  c['frame']=dict(axis=list(place.Rotation.multVec(V(0,0,1))),origin_mm=list(place.Base))
 return sh,c
for name,kw,want in [('spin_free',{},'YES'),('keyed',{'key':True},'YES'),('open_end',{'key':True,'bottom':False},'NO'),('oblique_keyed',{'key':True,'rotate':True},'YES'),('oblique_open',{'key':True,'bottom':False,'rotate':True},'NO'),('blocked_motion',{'key':True,'bottom':False,'block':True},None)]:
 sh,c=fixture(**kw);check(name,certificate(sh,c),want)
 if name=='spin_free':assert results[-1]['result']['evidence']['locks']==['tx','ty','tz','rx','ry']
 if name=='keyed':assert len(results[-1]['result']['evidence']['locks'])==6
# A subset witness with insufficient actual-contact coverage cannot become NO.
sh,c=fixture(key=True,bottom=False)
with patch('sweep.pair',return_value=unavailable('EXECUTION_ERROR','part_motion',{'reason':'injected kernel failure'})):
 r=certificate(sh,c);check('sweep_error_visible',r,None);assert r['category']=='EXECUTION_ERROR'
with patch('form_closure.patch_points',return_value=[]):
 r=certificate(*fixture(key=True));check('insufficient_subset_not_failure',r,None)
tool=Part.makeBox(1,1,1);obstacle=Part.makeBox(1,1,1)
check('occupied_endpoint',endpoint_arrival(tool,[0,0,0],{'obstacle':obstacle}),'NO')
check('clear_endpoint',endpoint_arrival(tool,[3,0,0],{'obstacle':obstacle}),'YES')
check('touching_endpoint',endpoint_arrival(tool,[1,0,0],{'obstacle':obstacle}),'YES')
with patch('initial_layout.exterior_arrival',return_value=unavailable('PIPELINE_GAP','exterior_arrival',{'reason':'no certified ray'})):
 check('clear_but_unresolved',endpoint_arrival(tool,[3,0,0],{'obstacle':obstacle}),None)
with patch('tool_paths.shifted',side_effect=RuntimeError('injected CAD failure')):
 r=guarded('assembly_tools',lambda:endpoint_arrival(tool,[0,0,0],{'obstacle':obstacle}));check('endpoint_error_visible',r,None);assert r['category']=='EXECUTION_ERROR'
from cad import objects
src=Path(sys.argv[1]);sh=objects(src/'assembly.step');si=json.loads((src/'structural_interfaces.json').read_text())
for c in si['connections']:
 if c.get('mechanism')!='split_ring_groove':continue
 want='YES' if c['a'].startswith('main') else 'NO';check('actual_'+c['id'],certificate(sh,c),want)
Path(sys.argv[2]).write_text(json.dumps(results,indent=2)+'\n');print('PASS',len(results),'native cases',flush=True)
