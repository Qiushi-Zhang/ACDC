"""Bounded prospective rigid-load-model -> actual-face component FEM pipeline."""
from pathlib import Path
import time
from subprocess import TimeoutExpired
from common import ROOT,read,write,sha,command,finding
from gearbox_load_model import build
from static_component_specs import compile_specs

def evaluate(source,run,man,inventory,kin):
    start=time.monotonic(); results=[]
    try:
        command([ROOT/'nominal_interfaces.py',source,run,run/'nominal_interfaces.json'],run/'nominal_interfaces.log',240,cad=True)
        model=build(man,inventory,kin,read(run/'nominal_interfaces.json'),read(source/'rotational_support.json'),read(run/'cad/bearing_envelopes.json'))
        write(run/'rigid_load_model.json',model)
        if model['status']!='PASS' or not model['mapping_complete']:
            return finding(False,'Complete rigid-body load path is not established; see affected bodies and interfaces',model_strength_verdict=None,
                           missing_evidence=model['unavailable_interfaces']+model['missing_evidence'])
        command([ROOT/'tooth_faces.py',run,run/'tooth_faces.json'],run/'tooth_faces.log',240,cad=True)
        compiled=compile_specs(man,inventory,kin,model,read(run/'tooth_faces.json'))
        setup=dict(method='rigid-static-component-screen-v2',input_step_sha256=sha(source/'assembly.step'),
                   model_sha256=sha(run/'rigid_load_model.json'),assumptions=model['assumptions'],**compiled)
        write(run/'analysis_setup.json',setup)
        if compiled['missing_evidence']:
            return finding(False,'Finite component boundary conditions incomplete',model_strength_verdict=None,missing_evidence=compiled['missing_evidence'])
        cases=sorted(compiled['cases'],key=lambda c:(c['part_id']!=man['output_instance_id'],c['part_id']))
        for case in cases:
            identity=case['part_id'];dest=run/'fem'/identity;dest.mkdir(parents=True,exist_ok=False)
            spec=case['spec'];spec['step']=str(run/'cad/parts'/(identity+'.step'));write(dest/'spec.json',spec)
            try:command([ROOT/'helpers/fast_fem.py',dest/'spec.json',dest/'solver'],dest/'driver.log',165,
                        extra_env={'FEM_BUDGET_LEDGER':str(run/'fem/budget.json')})
            except Exception as exc:
                if not (dest/'solver/result.json').exists():write(dest/'solver/result.json',dict(analysis_valid=False,status='ERROR',error=str(exc)))
            solver=read(dest/'solver/result.json');results.append(dict(part_id=identity,solver=solver))
            if solver.get('analysis_valid') and solver['status']=='FAIL':
                return finding(False,'Validated nominal component exceeds frozen material allowable',True,
                               failing_component=identity,model_strength_verdict='FAIL',solver=solver,component_results=results,
                               load_path_coverage_complete=False,elapsed_seconds=time.monotonic()-start)
        missing=[dict(part_id=r['part_id'],reason='Component solve unavailable: '+str(r['solver'].get('error','invalid numerical certificate')),
                      evidence_file='fem/'+r['part_id']+'/solver/result.json') for r in results if not r['solver'].get('analysis_valid')]
        required={p['instance_id'] for p in man['instances'] if p['material']=='PLA'}
        covered={r['part_id'] for r in results}|{e['part_id'] for e in compiled['exclusions']}
        if covered!=required:missing.append(dict(reason='Printed-component coverage mismatch',missing=sorted(required-covered)))
        complete=bool(results) and not missing and all(r['solver']['status']=='PASS' for r in results)
        return finding(complete,'All nonzero-load printed components pass both signs; remaining printed bodies have zero interface wrenches in the stated nominal model' if complete else 'Incomplete numerical strength coverage',
                       model_strength_verdict='PASS' if complete else None,component_results=results,missing_evidence=missing,
                       exclusions=compiled['exclusions'],load_path_coverage_complete=complete,elapsed_seconds=time.monotonic()-start,
                       scope='Conditional nominal torque screen; attachment adequacy remains independently gated by RS/FIT/SRC')
    except (ValueError,KeyError,RuntimeError,TimeoutExpired) as exc:
        return finding(False,'Static load model unavailable: '+str(exc),model_strength_verdict=None,
                       missing_evidence=[dict(reason=str(exc),evidence_file='rigid_load_model.json / nominal_interfaces.json / tooth_faces.json')],
                       component_results=results,elapsed_seconds=time.monotonic()-start)
