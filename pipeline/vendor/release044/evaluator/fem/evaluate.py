"""Public FEM-only runner. Writes a NEW evaluation directory; never a submission.

Usage: python3 evaluate.py SUBMISSION NEW_OUTPUT --prior-result RAW_RESULT_JSON
"""
import argparse,json,hashlib,os,subprocess,sys,time,resource
from pathlib import Path
from config import ROOT,RUNTIME,LIBS,FROZEN,PILOT,LEGACY,PROFILE,DEFAULT_MESH_SIZES,STRESS_SCORING_POLICY
REQUIRED=('assembly.step','design_manifest.json','structural_interfaces.json','fit_table.json',
          'assembly_plan.json','rotational_support.json','contract_extensions.json')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
def inputs(source):return {n:sha(source/n) for n in REQUIRED}
def code_binding():return {p.name:sha(p) for p in [*ROOT.glob('*.py'),ROOT/'profile.json']}

def admission(source,prior):
    r=json.loads(prior.read_text());hashes=inputs(source)
    if r.get('status')!='COMPLETE' or r.get('verdict')!='YES' or not r.get('complete_coverage') or not r.get('source_unchanged'):
        raise ValueError('An unchanged, complete passing non-FEM/pilot evaluation is required')
    if r.get('scope') not in ('pilot','benchmark_no_torque'):raise ValueError('Unsupported prerequisite evaluation scope')
    if any(r.get('input_hashes',{}).get(n)!=h for n,h in hashes.items()):raise ValueError('Prerequisite report does not bind these exact inputs')
    # Bind every prerequisite input, including newer full-profile extras.
    # Report-controlled paths are never allowed to escape the submission root.
    for n,h in r['input_hashes'].items():
        target=(source/n).resolve()
        if not target.is_relative_to(source.resolve()) or not target.is_file() or sha(target)!=h:
            raise ValueError('Changed, absent or unsafe prerequisite input: '+n)
        hashes[n]=h
    if set(r['expected_obligations'])!=set(r['checked_obligations']):raise ValueError('Prerequisite obligation coverage mismatch')
    if not all(x.get('status')=='DECIDED' and x.get('verdict')=='YES' for x in r['results']):raise ValueError('Prerequisite contains non-YES results')
    roots=[FROZEN,PILOT.parents[1]/'evaluator_releases/pilot_4']
    matches=[]
    for root in roots:
        binding=r.get('code_binding',{})
        files=list((root/'engine').glob('*.py'))+list((root/'contract').glob('*.json'))+list((root/'contract').glob('*.txt'))
        files += [root/'reference/baseline_mechanism_v2/tools.json',root/'engine/baseline_binding.json']
        expected={str(p.relative_to(root)):sha(p) for p in files}
        if binding==expected:matches.append(str(root))
    if len(matches)!=1:raise ValueError('Prerequisite evaluator code is not uniquely matched to a known frozen release')
    return dict(status='ADMITTED',input_hashes=hashes,prior_report=str(prior),prior_sha256=sha(prior),
      prior_scope=r['scope'],prior_checked_obligations=len(r['checked_obligations']),prior_evaluator=matches[0],
      scope_note='Pilot prerequisites cover four criteria only; this FEM evaluation does not upgrade them to a full non-FEM pass.')

def aggregate(results):
    levels=[]
    for h,cases in results:
        valid=all(c['numerical_valid'] and c['status'] in ('PASS','FAIL') for c in cases)
        peak=max((p|dict(torque_Nm=c['input_torque_Nm']) for c in cases for p in c['parts']),key=lambda p:p['max_von_mises_MPa'])
        critical=max((p|dict(torque_Nm=c['input_torque_Nm']) for c in cases for p in c['parts']),key=lambda p:p['max_utilization'])
        passed=valid and all(c['status']=='PASS' for c in cases)
        levels.append(dict(mesh_size_mm=h,numerical_valid=valid,verdict=('YES' if passed else 'NO') if valid else None,
          discrete_HC05_score=(8.77 if passed else 0.) if valid else None,peak_von_mises=peak,critical_material_utilization=critical,
          total_nodes=sum(p['nodes'] for p in cases[0]['parts']),total_elements=sum(p['elements'] for p in cases[0]['parts']),
          full_load_within_linear_regime=all(c['strength_decision']['full_load_within_linear_regime'] for c in cases),
          regime_warnings=[dict(torque_Nm=c['input_torque_Nm'],warnings=c['strength_decision'].get('regime_warnings',[]))
                           for c in cases if c['strength_decision'].get('regime_warnings')]))
    finest=levels[-1];convergence=dict(established=False,reason='At least two valid resolutions required')
    if len(levels)>1 and all(l['numerical_valid'] for l in levels[-2:]):
        a,b=levels[-2:];pv=abs(b['peak_von_mises']['max_von_mises_MPa']-a['peak_von_mises']['max_von_mises_MPa'])/b['peak_von_mises']['max_von_mises_MPa']
        pu=abs(b['critical_material_utilization']['max_utilization']-a['critical_material_utilization']['max_utilization'])/b['critical_material_utilization']['max_utilization']
        same=a['peak_von_mises']['part']==b['peak_von_mises']['part']
        convergence=dict(established=pv<=.1 and pu<=.1 and same,peak_von_mises_relative_change=pv,peak_utilization_relative_change=pu,
          peak_part_stable=same,tolerance=.1,scope='Two-resolution indicator, not a rigorous continuum error bound or physical-contact validation')
    return dict(profile=PROFILE,benchmark_mesh_profile_compatible=tuple(h for h,_ in results)==DEFAULT_MESH_SIZES,
      mesh_policy='Same nominal target for every deformable solid; no per-role size override',
      torque_cases_Nm=[-.119375,.119375],criterion='HC-05',maximum_points=8.77,
      nominal_discrete_verdict=finest['verdict'],nominal_discrete_score=finest['discrete_HC05_score'],canonical_mesh_size_mm=finest['mesh_size_mm'],
      mesh_convergence=convergence,converged_peak_stress_claim=convergence['established'],physical_strength_certified=False,
      scoring_policy=STRESS_SCORING_POLICY,deformation_limits_are_diagnostic_only=True,calibration_required=True,
      levels=levels,scope='Deterministic linear nominal assembly stress screen. Seated bilateral contacts, ideal no-creep fits and bonded thread transfer are explicit model assumptions.')

def command(script,args,out,cad=False,timeout=1800):
    from runtime_env import clean_env
    env=clean_env(out,cad)
    argv=([str(RUNTIME/'AppRun'),'python'] if cad else ['/usr/bin/python3'])+[str(ROOT/script),*map(str,args)]
    log=out/(Path(script).stem+'_'+str(time.time_ns())+'.log')
    def limits():resource.setrlimit(resource.RLIMIT_AS,(8*1024**3,8*1024**3))
    started=time.perf_counter();status='ERROR'
    try:
        with log.open('w') as f:subprocess.run(argv,env=env,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=timeout,
          preexec_fn=limits if script=='assemble.py' else None)
        status='COMPLETE'
    finally:
        timing_path=out/'timing.json';timing=json.loads(timing_path.read_text()) if timing_path.exists() else dict(stages=[])
        timing['stages'].append(dict(script=script,args=list(map(str,args)),status=status,
            wall_seconds=time.perf_counter()-started,log=log.name))
        dump(timing_path,timing)

def run(source,out,prior,mesh_sizes):
    started=time.perf_counter()
    source=source.resolve();out=out.resolve();prior=prior.resolve()
    protected=(source,FROZEN.parent,PILOT.parents[1],LEGACY)
    if any(out.is_relative_to(p) for p in protected):raise ValueError('Output must be outside immutable input/evaluator roots')
    out.mkdir(parents=True,exist_ok=False)
    admitted=admission(source,prior);dump(out/'admission.json',admitted)
    binding=code_binding()
    command('test_fem.py',[out/'verification'],out)
    command('extract.py',[source,out/'cad'],out,cad=True)
    command('shoulders.py',[source,out/'cad'],out,cad=True)
    results=[]
    for h in mesh_sizes:
        md=out/('mesh_'+str(h));command('mesh.py',[out/'cad',md,h],out);cases=[]
        for sign in (1,-1):
            dest=out/('solve_'+str(h)+'_'+str(sign));command('assemble.py',[out/'cad',md,dest,sign],out)
            cases.append(json.loads((dest/'result.json').read_text()))
        results.append((h,cases))
    if any(sha(source/n)!=h for n,h in admitted['input_hashes'].items()):raise ValueError('Submission changed during FEM evaluation')
    if code_binding()!=binding:raise ValueError('Evaluator changed during FEM evaluation')
    result=aggregate(results);result.update(input_hashes=admitted['input_hashes'],source_unchanged=True,code_binding=binding)
    dump(out/'result.json',result);print(json.dumps({k:result[k] for k in ('nominal_discrete_verdict','nominal_discrete_score','mesh_convergence')},indent=2))
    timing=json.loads((out/'timing.json').read_text());timing.update(status='COMPLETE',
        total_wall_seconds=time.perf_counter()-started,mesh_sizes_mm=mesh_sizes,
        reuse='Fresh output directory; no preexisting mesh or response cache reused',
        scope='Admission, solver self-checks, CAD extraction, shoulder mapping, meshing, both torque solves, full field writes, numerical validation, source/code checks and scoring; excludes non-FEM prerequisite evaluation and presentation packaging')
    dump(out/'timing.json',timing)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);p.add_argument('--prior-result',required=True,type=Path)
    p.add_argument('--mesh-sizes',default=','.join(map(str,DEFAULT_MESH_SIZES)),help='Diagnostic override; benchmark uses the default uniform 0.6 mm profile');a=p.parse_args()
    sizes=list(map(float,a.mesh_sizes.split(',')))
    if not sizes or any(not 0<x<float('inf') for x in sizes) or sizes!=sorted(set(sizes),reverse=True):p.error('Use one or more decreasing finite positive mesh sizes')
    existed=a.output.exists()
    try:run(a.source,a.output,a.prior_result,sizes)
    except Exception as error:
        if not existed and a.output.is_dir():dump(a.output/'error.json',dict(status='EVALUATION_ERROR',engineering_verdict=None,score=None,type=type(error).__name__,reason=str(error)))
        raise
