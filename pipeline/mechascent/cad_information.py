"""Credential-free original-CAD inspection and validated information adoption.

This is an explicit orchestration extension, not a modification of release040.
The only new mechanical data consumer accepts an axial moving-group proposal.
The original complete support equations and whole-body sweep validate it.
All affected mechanical producers are then rerun; no prior stress is reused.
"""
import copy
import importlib
import json
import os
import signal
import subprocess
import time
from pathlib import Path
from .config import ROOT,read
from .files import digest,write,tree
from .release import SOURCE,imports,verify
from .information import action,VERSION

DEPENDENTS={'bearing_support','transmission','all_component_static_strength','metrics'}

def dispatch(source,output,selected,raw,gap,deadline):
    """Bounded, credential-free child. Caller provides no shell/code actions."""
    selected=action(selected);output=Path(output);output.mkdir(parents=True,exist_ok=False)
    control=dict(source=str(Path(source).resolve()),output=str(output),action=selected,raw=raw,gap=gap)
    write(output/'request.json',control)
    from .runtime import CANONICAL
    runtime=Path(CANONICAL['freecad'])
    # AppRun is Python3.11 and uses its bundled numerical stack. The standalone
    # controller's Python3.12 cadlibs must never shadow these extension modules.
    env=dict(PATH='/usr/bin:/bin',PYTHONPATH=':'.join([str(Path(__file__).resolve().parents[1]),str(runtime/'usr/lib'),
             str(SOURCE),str(SOURCE/'evaluator/engine'),CANONICAL['baseline'],CANONICAL['baseline']+'/helpers']),
             PYTHONDONTWRITEBYTECODE='1',QT_QPA_PLATFORM='offscreen',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',
             XDG_CACHE_HOME=str(output/'cache'),XDG_CONFIG_HOME=str(output/'config'),TMPDIR=str(output))
    command=[str(runtime/'AppRun'),'python','-m','mechascent.cad_information',str(output/'request.json')]
    remaining=deadline-time.monotonic()
    if remaining<=0:raise TimeoutError('Information deadline before CAD dispatch')
    with (output/'worker.log').open('w') as log:
        p=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:p.wait(timeout=remaining)
        except BaseException:
            if p.poll() is None:os.killpg(p.pid,signal.SIGKILL)
            p.wait();raise
    if p.returncode:raise RuntimeError('CAD information worker failed; inspect worker.log')
    return read(output/'response.json')

def context(source,output,raw,inspect_only=False):
    imports()
    import bootstrap
    bootstrap.activate()
    from worker import code_binding,development_binding
    from compiler import compile_submission
    from cad import objects
    verify()
    compiled=compile_submission(source,'benchmark')
    if compiled['status']!='READY':raise ValueError('Information requires a currently admitted submission')
    if (raw.get('input_hashes')!=compiled['input_hashes'] or raw.get('code_binding')!=code_binding()
        or raw.get('development_supervisor_binding')!=development_binding() or raw.get('legacy_binding')!=bootstrap.BINDING
        or raw.get('source_unchanged') is not True):raise ValueError('Original report/source/runtime binding differs')
    expected=[j['id'] for j in compiled['jobs']]
    if raw.get('checked_obligations')!=expected or [r['id'] for r in raw['results']]!=expected:raise ValueError('Incomplete original obligation population')
    for j,r in zip(compiled['jobs'],raw['results']):
        if any(j[k]!=r[k] for k in ('id','method','source_path')):raise ValueError('Original job binding differs')
        if r.get('error') and not inspect_only:raise ValueError('Coding errors cannot be repaired by information')
    docs=compiled['documents'];shapes=objects(source/'assembly.step')
    if set(shapes)!={r['instance_id'] for r in docs['design_manifest.json']['instances']}:raise ValueError('CAD inventory mismatch')
    fixtures=objects(source/'assembly_fixtures.step') if docs['assembly_plan.json'].get('resources') else {}
    external=objects(source/'external_mounting.step')
    if set(fixtures)!=set(docs['assembly_plan.json'].get('resources',[])) or set(shapes)&set(fixtures) or (set(shapes)|set(fixtures))&set(external):raise ValueError('Fixture inventory mismatch')
    shapes.update(fixtures);shapes.update(external)
    return dict(shapes=shapes,documents=docs,source=source,output=output,catalog=None,scope='benchmark',compiled=compiled,
                code_binding=code_binding(),job_results={r['id']:copy.deepcopy(r) for r in raw['results']})

def measure(ctx,selected):
    import math
    from brep_bounds import bounds
    from cad_predicates import face
    def box(s):
        b=bounds(s);return {axis:[getattr(b,axis+'Min'),getattr(b,axis+'Max')] for axis in 'XYZ'}
    def entity(ref):
        return face(ctx['shapes'],ref)[1] if ':Face' in ref else ctx['shapes'][ref]
    a=selected['arguments']
    if selected['tool']=='inspect_pair':
        x,y=entity(a['first']),entity(a['second']);distance,points,_=x.distToShape(y)
        return dict(status='MEASURED',references=a,distance_mm=distance,common_volume_mm3=abs(x.common(y).Volume),
                    nearest_points_mm=[[list(u),list(v)] for u,v in points[:16]],
                    qualification='Numerical original BRep measurement; no inferred restraint, force, or path')
    body=ctx['shapes'][a['instance']];start=a['face_start']-1
    if start>=len(body.Faces):raise ValueError('Face page outside original body')
    faces=[]
    for index in range(start,min(start+a['face_count'],len(body.Faces))):
        f=body.Faces[index];row=dict(id=a['instance']+':Face'+str(index+1),surface=type(f.Surface).__name__,
            orientation=f.Orientation,area_mm2=f.Area,center_mm=list(f.CenterOfMass),bounds_mm=box(f))
        for key in ('Axis','Center','Radius','SemiAngle'):
            if hasattr(f.Surface,key):
                v=getattr(f.Surface,key);row[key]=list(v) if key in ('Axis','Center') else float(v)
        if row['surface']=='Plane':
            row['measured_normal']=list(f.normalAt(*f.Surface.parameter(f.CenterOfMass)))
        faces.append(row)
    return dict(status='MEASURED',instance=a['instance'],valid=body.isValid(),solids=len(body.Solids),volume_mm3=body.Volume,
                center_mm=list(body.CenterOfMass),bounds_mm=box(body),total_faces=len(body.Faces),faces=faces,
                next_face=start+len(faces)+1 if start+len(faces)<len(body.Faces) else None)

def validate_escape(ctx,original,proposal,gap):
    """Replay the complete producer before trusting its matrix or geometry."""
    import numpy as np
    from bearing_support import evaluate
    job=next(j for j in ctx['compiled']['jobs'] if j['id']==gap['job'])
    if job['method']!='bearing_support':raise ValueError('Witness targets a different predicate')
    fresh=evaluate(ctx,job['arguments'])
    if fresh!=original['evidence']:raise ValueError('Original unresolved support evidence did not replay exactly')
    if (fresh.get('category')!='PIPELINE_GAP' or fresh['evidence'].get('reason')!=
        'Finite ring retention remains unresolved; instantaneous contact network is complete'):
        raise ValueError('No complete finite-retention-only support gap')
    e=fresh['evidence'];q=next(q for q in e['ring_ownership'] if q['a']==gap['ring'])
    if q!=gap['current_evidence'] or q['b']!=gap['owner'] or q.get('unresolved_subchecks')!=['finite_axial_retention'] or q.get('verdict') is not None:
        raise ValueError('Ring gap changed or has another failure')
    from support_network import Network
    ids={r['instance_id'] for r in ctx['documents']['design_manifest.json']['instances']}
    sh={n:ctx['shapes'][n] for n in ids};net=Network({n:list(s.CenterOfMass) for n,s in sh.items()})
    matrix=e['matrix']
    if net.names!=matrix['bodies'] or net.scale!=matrix['length_scale_mm']:raise ValueError('Network ordering/scale differs')
    net.eq=[np.array(r) for r in matrix['equalities']];net.ub=[np.array(r) for r in matrix['unilateral_rows']]
    net.labels=matrix['equality_labels'];net.planar_patches=matrix.get('planar_patches',[])
    bearing=next(b for b in job['arguments']['support']['bearings'] if any(b[k]['instance']==gap['ring'] for k in ('inner_ring','outer_ring')))
    measured=next(b for b in e['bearings'] if b['bearing_id']==bearing['bearing_id'])
    axis=np.array(measured['axis'],dtype=float);axis/=np.linalg.norm(axis)
    moving=set(proposal['moving'])
    if not moving<=ids or proposal['ring']!=gap['ring']:raise ValueError('Unknown or changed original bodies')
    if (gap['ring'] in moving)==(gap['owner'] in moving):raise ValueError('Ring and owner must separate')
    velocity=axis*proposal['sign']*(1 if gap['ring'] in moving else -1)
    witness=dict(body_twists={n:dict(translation=velocity.tolist() if n in moving else [0.,0.,0.],rotation_per_mm=[0.,0.,0.]) for n in net.names})
    from axial_escape import certify
    proof=certify(sh,net,gap['ring'],gap['owner'],axis,measured['point_mm'],witness,proposal['sign'])
    if proof is None:return None
    # The same-occurrence counterexample decides the support conjunction under
    # the original law. Other unavailable subchecks remain in the audit.
    evidence=copy.deepcopy(e);row=next(r for r in evidence['ring_ownership'] if r['a']==gap['ring'])
    row.update(verdict='NO',axial_exit=proof);row.pop('unresolved_subchecks',None)
    evidence.pop('reason',None)
    evidence['information_resolution']=dict(protocol=VERSION,original_evidence_sha256=digest(e),
        proposal=proposal,proof_sha256=digest(proof),changed_physics=False,changed_submission=False)
    return dict(category='ENGINEERING',verdict='NO',predicate='bearing_support',evidence=evidence)

def rerun(ctx,raw,gap,validated):
    """Explicit full dependency closure; reuse no old loaded fields."""
    from registry import METHODS
    from execution import execution_plan
    from fem_outcome_policy import valid_result
    from benchmark_score import assemble
    rows={r['id']:copy.deepcopy(r) for r in raw['results']};changed=[];order=[]
    for job in execution_plan(ctx['compiled']):
        if job['method'] not in DEPENDENTS:continue
        started=time.monotonic()
        if job['id']==gap['job']:result=validated
        else:
            module,name=METHODS[job['method']]['handler'].split(':')
            result=getattr(importlib.import_module(module),name)(ctx,job['arguments'])
        if result.get('category')=='ENGINEERING' and result.get('verdict') in ('YES','NO') and result.get('evidence'):
            row=dict(status='DECIDED',verdict=result['verdict'],evidence=result['evidence'])
        elif valid_result(ctx,job,result):
            row=dict(status='DECIDED',verdict='NO',evidence=result['evidence'],decision_basis='BENCHMARK_POLICY',
                     physical_strength_verdict=None,fem_execution=result['evidence']['fem_execution'],policy_id=result['evidence']['policy_id'])
        else:row=dict(status='EVALUATOR_ERROR',verdict=None,evidence=result,reason='Validated information did not resolve affected obligation')
        row.update(id=job['id'],method=job['method'],source_path=job['source_path'],elapsed_seconds=time.monotonic()-started)
        rows[job['id']]=row;ctx['job_results'][job['id']]=row;changed.append(job['id']);order.append(job['id'])
    result=copy.deepcopy(raw);result['results']=[rows[j['id']] for j in ctx['compiled']['jobs']]
    result['evaluator_errors']=[r['id'] for r in result['results'] if r['status']!='DECIDED']
    result['demonstrated_failures']=[r['id'] for r in result['results'] if r['verdict']=='NO' and r.get('decision_basis')!='BENCHMARK_POLICY']
    result['policy_decisions']=[r['id'] for r in result['results'] if r.get('decision_basis')=='BENCHMARK_POLICY']
    result['complete_coverage']=not result['evaluator_errors'];result['benchmark_report']=assemble(result,ctx)
    complete=result['benchmark_report']['status']=='COMPLETE' and result['complete_coverage']
    result.update(status='COMPLETE' if complete else 'EVALUATOR_ERROR',score=result['benchmark_report']['score'] if complete else None,
                  feasible=result['benchmark_report']['feasible'] if complete else None,verdict='NO' if complete else None,
                  affected_jobs=changed,reused_obligations=[r['id'] for r in result['results'] if r['id'] not in changed])
    result['information_adoption']=dict(protocol=VERSION,previous_result_sha256=digest(raw),proposal_evidence_sha256=digest(validated),
        affected_execution_order=order,unchanged_core_sha256=verify()['source_sha256'],extension_sources=extension_hashes())
    return result

def extension_hashes():
    from .files import sha
    return {name:sha(Path(__file__).with_name(name)) for name in ('cad_information.py','information.py','inspection.py')}

def run(control):
    source=Path(control['source']);output=Path(control['output']);selected=action(control['action']);raw=control['raw'];gap=control['gap']
    before=tree(source);code=extension_hashes();ctx=context(source,output,raw,inspect_only=selected['tool'] in ('inspect_body','inspect_pair'))
    if selected['tool'] in ('inspect_body','inspect_pair'):response=measure(ctx,selected)
    elif selected['tool']=='certify_axial_escape':
        old=next(r for r in raw['results'] if r['id']==gap['job'])
        validated=validate_escape(ctx,old,selected['arguments'],gap)
        if validated is None:response=dict(status='REJECTED_WITNESS',reason='Original full-network or continuous-volume certificate did not pass; no opposite verdict inferred')
        else:
            result=rerun(ctx,raw,gap,validated)
            write(output/'result.json',result)
            response=dict(status='VALIDATED_AND_REEVALUATED',evidence_sha256=digest(validated),result=result,
                          result_path=str(output/'result.json'))
    else:raise ValueError('Unsupported CAD action')
    if tree(source)!=before or extension_hashes()!=code:raise ValueError('Source or extension changed during check')
    verify()
    response['binding']=dict(inputs=before,prior_report_sha256=digest(raw),action_sha256=digest(selected),extension=code)
    write(output/'response.json',response);return response

if __name__=='__main__':
    import sys
    control=read(sys.argv[1])
    try:run(control)
    except (ValueError,KeyError,IndexError) as exc:
        write(Path(control['output'])/'response.json',dict(status='REJECTED',reason=str(exc),binding=dict(
            inputs=tree(control['source']),prior_report_sha256=digest(control['raw']),
            action_sha256=digest(control['action']),extension=extension_hashes())))
