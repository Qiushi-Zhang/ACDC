"""Actual CAD fixtures for information witness validation; zero model calls.

Fixtures test the proposed-data consumer, not held-out whole-design acceptance.
The producer is supplied a complete fixture network; its replay is explicitly
mocked here to isolate proposal validation. Original CAD sweeps are real.
"""
import copy,json,sys
from pathlib import Path
from unittest.mock import patch
from mechascent.release import imports,verify
imports()
import bootstrap
bootstrap.activate()
import FreeCAD as A,Part
import numpy as np
from support_network import Network
from mechascent.cad_information import validate_escape,rerun
from mechascent.information import supported_gaps
from mechascent.files import write,digest

def fixture(obstacle=False,restrained=False):
    sh={'shaft':Part.makeCylinder(1,4), 'ring':Part.makeCylinder(2,1,A.Vector(0,0,1)).cut(Part.makeCylinder(1,1,A.Vector(0,0,1))).Solids[0]}
    if obstacle:sh['stop']=Part.makeCylinder(3,1,A.Vector(0,0,3))
    net=Network({n:list(s.CenterOfMass) for n,s in sh.items()})
    locks=['tx','ty','tz','rx','ry','rz']
    net.joint('shaft',None,[0,0,1],[0,0,0],locks,'ground')
    if obstacle:net.joint('stop',None,[0,0,1],[0,0,0],locks,'stop')
    net.joint('ring','shaft',[0,0,1],[0,0,1],locks if restrained else ['tx','ty','rx','ry','rz'],'seat')
    q=dict(a='ring',b='shaft',verdict=None,unresolved_subchecks=['finite_axial_retention'])
    evidence=dict(reason='Finite ring retention remains unresolved; instantaneous contact network is complete',
        ring_ownership=[q],bearings=[dict(bearing_id='b',axis=[0,0,1],point_mm=[0,0,1])],
        matrix=dict(bodies=net.names,length_scale_mm=net.scale,equalities=[r.tolist() for r in net.eq],
                    unilateral_rows=[],equality_labels=net.labels))
    result=dict(category='PIPELINE_GAP',verdict=None,predicate='bearing_support',evidence=evidence)
    raw=dict(results=[dict(id='bearing_support',method='bearing_support',status='EVALUATOR_ERROR',evidence=result)],
             benchmark_report=dict(criteria=[dict(id='RS-01',status='EVALUATOR_ERROR')]))
    job=dict(id='bearing_support',method='bearing_support',arguments=dict(support=dict(bearings=[dict(bearing_id='b',
        inner_ring=dict(instance='ring'),outer_ring=dict(instance='shaft'))])))
    ctx=dict(shapes=sh,documents={'design_manifest.json':{'instances':[{'instance_id':n} for n in sh]}},compiled={'jobs':[job]})
    return ctx,raw,result

out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=False);checks=[]
for name,obstacle,restrained,moving,expected in [
    ('clear_escape',False,False,['ring'],True),('blocked_full_volume',True,False,['ring'],False),
    ('original_restraint',False,True,['ring'],False)]:
    ctx,raw,result=fixture(obstacle,restrained);before=digest(raw);volumes={n:s.Volume for n,s in ctx['shapes'].items()}
    with patch('bearing_support.evaluate',return_value=copy.deepcopy(result)):
        proof=validate_escape(ctx,raw['results'][0],dict(ring='ring',moving=moving,sign=1),supported_gaps(raw)[0][0])
    assert (proof is not None)==expected
    assert digest(raw)==before and {n:s.Volume for n,s in ctx['shapes'].items()}==volumes
    if proof:
        exit_proof=proof['evidence']['ring_ownership'][0]['axial_exit']
        assert exit_proof['endpoint_axial_overlap_mm']<0 and exit_proof['certificate']['verdict']=='YES'
    checks.append(dict(name=name,accepted=proof is not None,proof=proof,unchanged_original_report=True,unchanged_CAD=True))
ctx,raw,result=fixture()
with patch('bearing_support.evaluate',return_value=dict(result,evidence={'forged':True})):
    try:validate_escape(ctx,raw['results'][0],dict(ring='ring',moving=['ring'],sign=1),supported_gaps(raw)[0][0])
    except ValueError:checks.append(dict(name='stale_network_rejected',accepted=False))
    else:raise AssertionError('Unreplayed matrix accepted')

# Producer callbacks are mocked solely to audit the affected dependency closure:
# no mock result is reported as a new FEM or whole-design measurement.
from contextlib import ExitStack
methods=['inventory','bearing_support','transmission','all_component_static_strength','metrics','assembly_translation']
jobs=[dict(id=m,method=m,arguments={},source_path='/'+m) for m in methods]
rows=[dict(id=m,method=m,status='DECIDED',verdict='YES',source_path='/'+m,evidence={'old':m}) for m in methods]
raw=dict(results=rows,benchmark_report={},source_unchanged=True)
original=copy.deepcopy(raw);ctx=dict(compiled={'scope':'benchmark','jobs':jobs},job_results={r['id']:copy.deepcopy(r) for r in rows})
seen=[]
def callback(method):
    def execute(context,args):
        assert context['job_results']['bearing_support']['evidence']=={'new':'verified'}
        if method=='all_component_static_strength':assert context['job_results']['transmission']['evidence']=={'fresh':'transmission'}
        seen.append(method);return dict(category='ENGINEERING',verdict='YES',evidence={'fresh':method})
    return execute
with ExitStack() as stack:
    for module,method in [('benchmark_transmission','transmission'),('fem_adapter','all_component_static_strength'),('benchmark_metrics','metrics')]:
        stack.enter_context(patch(module+'.evaluate',side_effect=callback(method)))
    stack.enter_context(patch('benchmark_score.assemble',return_value={'status':'COMPLETE','score':12.,'feasible':False}))
    new=rerun(ctx,raw,{'job':'bearing_support'},dict(category='ENGINEERING',verdict='NO',evidence={'new':'verified'}))
assert seen==['transmission','all_component_static_strength','metrics']
assert new['affected_jobs']==['bearing_support']+seen
assert new['results'][0]==rows[0] and new['results'][-1]==rows[-1] and raw==original
checks.append(dict(name='dependency_closure',status='PASS',executed=seen,unchanged_rows_exact=True,
    scope='Mocked stage callbacks verify execution/data flow only; no FEM claim'))
write(out/'result.json',dict(status='PASS',release=verify(),checks=checks,paid_calls=0,
    scope='Real CAD continuous-sweep and original-equation fixtures, mocked fixture producer replay; not actual complete design acceptance'))
print(json.dumps(dict(status='PASS',checks=len(checks),paid_calls=0)))
