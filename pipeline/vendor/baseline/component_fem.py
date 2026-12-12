"""Validate structured interpretation, compile finite CAD face patches, solve.

The interpreter supplies face ownership, not stresses or scores. All wrenches
are checked against independently derived stage equilibrium before a solve.
"""
import argparse,math,time,shutil
from pathlib import Path
import numpy as np
from common import ROOT,read,write,sha,command,finding

def face_selector(f):
    lo,hi=np.array(f['bbox_mm'],float);tol=.002
    result={'box':[(lo-tol).tolist(),(hi+tol).tolist()]}
    if f['type']=='Plane':result['plane']={'normal':f['Axis'],'point':f['center_mm'],'tolerance_mm':.001}
    elif f['type']=='Cylinder':result['cylinder']={'origin':f['Center'],'axis':f['Axis'],'radius_mm':f['Radius'],'tolerance_mm':.08}
    elif f['type']=='Cone':result['cone']={'apex':f['Apex'],'axis':f['Axis'],'semiangle_rad':f['SemiAngle'],'tolerance_mm':.08}
    elif f['type']=='SurfaceOfExtrusion':
        # Identity is resolved uniquely against the OCC model in the mesher.
        # The box only clips; it can never substitute for face ownership.
        result['cad_face']={k:f[k] for k in ('area_mm2','center_mm','inertia_com_mm4')}
    else:raise ValueError('Unsupported finite-face surface '+f['type'])
    return result

def wrench(loads):
    f=np.zeros(3);m=np.zeros(3)
    for l in loads:
        q=np.array(l['force_N'],float);f+=q;m+=np.cross(l['moment_center_mm'],q)+np.array(l.get('moment_Nmm',[0,0,0]))
    return f,m

def expected_gear_loads(id,kin):
    loads=[]
    for table in kin['loads']:
        stage=next(s for s in kin['stages']if s['sun']==table['sun']);mod=stage['module_mm'];rs=mod*stage['teeth']['sun']/2;rr=mod*stage['teeth']['ring']/2;rp=mod*stage['teeth']['planet']/2
        for p in table['pins']:
            xy=np.array(p['axis_xy_mm']);u=np.r_[xy/np.linalg.norm(xy),0];t=np.array([-u[1],u[0],0]);z=p['gear_plane_z_mm'];ft=table['Ft_N'];fr=table['Fr_N']
            measure={r['instance_id']:r for r in stage['measurements']}
            def add(q,c,radius,axis,mate):
                own=measure[id].get('tooth_axial_range_mm',[-1e6,1e6]);other=measure[mate].get('tooth_axial_range_mm',[-1e6,1e6]);zr=[max(own[0],other[0]),min(own[1],other[1])]
                if zr[1]<=zr[0]:raise ValueError('No actual tooth-face axial overlap')
                loads.append({'force_N':q.tolist(),'moment_center_mm':c.tolist(),'moment_Nmm':[0,0,0], 'radial_band':{'axis_xy_mm':list(axis),'radii_mm':[radius-mod/2,radius+mod/2],'axial_range_mm':zr}})
            if id==table['sun']:add(-ft*t-fr*u,np.r_[rs*u[:2],z],rs,[0,0],p['planet'])
            if id==table['ring']:add(-ft*t+fr*u,np.r_[rr*u[:2],z],rr,[0,0],p['planet'])
            if id==p['planet']:
                add(ft*t+fr*u,np.r_[xy-rp*u[:2],z],rp,xy,table['sun']);add(ft*t-fr*u,np.r_[xy+rp*u[:2],z],rp,xy,table['ring'])
    return loads

def complete_strength_certificate(required,output,output_solver,results,exclusions):
    """An actual PASS route only after every required printed solid is covered.
    The pre-solved output may be omitted from additional cases; no designer
    zero-load exclusion can substitute for a component certificate here.
    """
    ids=[x['part_id']for x in results]
    omitted=[x['part_id']for x in exclusions]
    valid=lambda r:r.get('analysis_valid')is True and r.get('status')=='PASS' and {c.get('torque_sign')for c in r.get('cases',[])}=={-1,1} and all(c.get('status')=='PASS'for c in r['cases'])
    return (set(ids)|{output}==set(required) and output not in ids and len(ids)==len(set(ids))
            and omitted==[output] and valid(output_solver) and all(valid(x['solver'])for x in results))

def validate_mapping(mapping,man,inventory,kin):
    parts={x['instance_id']:x for x in inventory['parts']};required={x['instance_id']for x in man['instances']if x['material']=='PLA'}
    assigned=[c['part_id']for c in mapping['cases']]+[c['part_id']for c in mapping['exclusions']]
    if len(assigned)!=len(set(assigned))or set(assigned)!=required:raise ValueError('Missing/duplicate component case/exclusion coverage')
    if set(mapping['coverage'])!=required or len(mapping['coverage'])!=len(required):raise ValueError('Coverage list mismatch')
    output=man['output_instance_id'];evidence=[];compiled=[]
    # Exclusions are never enough to certify positive whole-system strength:
    # their mechanical validity needs review. A valid failure still suffices.
    for c in mapping['cases']:
        id=c['part_id'];p=parts[id];fs={f['face']:f for f in p['faces']};fixed=c['fixed_faces']
        if not fixed or len(set(fixed))!=len(fixed)or not c['loads']:raise ValueError('Empty/duplicate fixed face or no loads '+id)
        if any(i not in fs for i in fixed):raise ValueError('Unknown fixed face '+id)
        if len(fixed)>max(20,len(fs)//4):raise ValueError('Excessive fixed patch coverage '+id)
        used=[]
        for l in c['loads']:
            ids=l['faces']
            if not ids or len(ids)!=len(set(ids))or any(i not in fs for i in ids):raise ValueError('Invalid load faces '+id)
            if set(ids)&set(fixed):raise ValueError('Load/support face overlap '+id)
            if not all(np.isfinite(np.array(l[k],float)).all()and len(l[k])==3 for k in ['force_N','moment_center_mm','moment_Nmm']):raise ValueError('Invalid wrench '+id)
            used+=ids
        if len(used)!=len(set(used)):raise ValueError('Duplicate loaded facets '+id)
        f,m=wrench(c['loads']);claimedf=np.array(c['expected_applied_force_N']);claimedm=np.array(c['expected_applied_moment_origin_Nmm'])
        if not np.allclose(f,claimedf,rtol=1e-6,atol=1e-5)or not np.allclose(m,claimedm,rtol=1e-6,atol=1e-4):raise ValueError('Claimed resultant mismatch '+id)
        expected=expected_gear_loads(id,kin)
        check={'part_id':id,'fixed_faces':fixed,'loaded_faces':used,'force_N':f.tolist(),'moment_Nmm':m.tolist()}
        if expected:
            ef,em=wrench(expected)
            if not np.allclose(f,ef,rtol=1e-5,atol=1e-4)or not np.allclose(m,em,rtol=1e-5,atol=1e-3):raise ValueError('Independent gear equilibrium mismatch '+id+': '+str((m,em)))
            if len(expected)!=len(c['loads']):raise ValueError('Mesh force count mismatch '+id)
            remaining=list(range(len(expected)))
            for l in c['loads']:
                matches=[j for j in remaining if np.allclose(l['force_N'],expected[j]['force_N'],rtol=1e-5,atol=1e-4)and np.allclose(wrench([l])[1],wrench([expected[j]])[1],rtol=1e-5,atol=1e-3)]
                if len(matches)!=1:raise ValueError('Per-mesh wrench mismatch '+id)
                l['_radial_band']=expected[matches[0]]['radial_band']
                remaining.remove(matches[0])
            check['independent_gear_wrenches_verified']=True
        else:
            # The remaining stationary base receives all ring and motor reaction.
            if np.linalg.norm(f)>1e-4 or abs(abs(m[2])-1910)>1e-3:raise ValueError('Base reaction not equal full output torque '+id)
            check['independent_total_reaction_verified']=True
        spec={'fixed_patches':[{'any_of':[face_selector(fs[i])for i in fixed]}], 'loads':[{**{k:v for k,v in l.items()if k not in ['faces','interface_role','derivation','_radial_band']},'selector':{'any_of':[face_selector(fs[i])for i in l['faces']],**({'radial_band':l['_radial_band']}if '_radial_band'in l else {})}}for l in c['loads']]}
        compiled.append((id,spec));evidence.append(check)
    if any(c['part_id']==output for c in mapping['cases']):raise ValueError('Output already solved; duplicate case')
    return compiled,evidence

def execute(run,mapping_path,out):
    run=Path(run).resolve();out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False);t=time.monotonic()
    prov=read(run/'provenance.json');source=Path(prov['source']);man=read(source/'design_manifest.json');inv=read(run/'cad/inventory.json');kin=read(run/'kinematics.json');mapping=read(mapping_path)
    command([ROOT/'mapping_geometry.py',run,mapping_path,out/'geometry_validation.json'],out/'geometry_validation.log',240,cad=True)
    compiled,evidence=validate_mapping(mapping,man,inv,kin)
    write(out/'mapping.json',mapping);write(out/'validation.json',{'mapping_sha256':sha(mapping_path),'wrench_checks':evidence,'code_sha256':sha(Path(__file__)),'helper_sha256':sha(ROOT/'helpers/fast_fem.py')})
    results=[]
    # Deterministic upstream-to-downstream ordering independent of result.
    order={s['sun']:i for i,s in enumerate(kin['stages'])}
    compiled.sort(key=lambda x:(order.get(x[0],100),x[0]))
    for id,spec in compiled:
        dest=out/id;dest.mkdir();spec['step']=str(run/'cad/parts'/f'{id}.step');write(dest/'spec.json',spec)
        write(out/'status.json',{'status':'RUNNING','part':id,'completed':[x['part_id']for x in results]})
        try:command([ROOT/'helpers/fast_fem.py',dest/'spec.json',dest/'solver'],dest/'driver.log',timeout=165,extra_env={'FEM_BUDGET_LEDGER':str(out/'budget.json')})
        except Exception as e:
            if not (dest/'solver/result.json').exists():write(dest/'solver/result.json',{'analysis_valid':False,'status':'ERROR','error':str(e)})
        r=read(dest/'solver/result.json');results.append({'part_id':id,'solver':r})
        if not r.get('analysis_valid'):
            write(out/'numerical_errors.json',[{'part_id':x['part_id'],'error':x['solver'].get('error')}for x in results if not x['solver'].get('analysis_valid')]);continue
        if r['status']=='FAIL':
            result=finding(False,'Validated prescribed-load component exceeds frozen allowable; remaining solves omitted under first-failure rule.',True,model_strength_verdict='FAIL',failing_component=id,solver=r,component_results=results,load_path_coverage_complete=False,interpreted_mapping_sha256=sha(mapping_path),elapsed_seconds=time.monotonic()-t)
            write(out/'result.json',result);write(out/'status.json',{'status':'COMPLETE','verdict':'FAIL','part':id});return result
    required={p['instance_id']for p in man['instances']if p['material']=='PLA'}
    output_solver=read(run/'fem/component/result.json')
    complete=complete_strength_certificate(required,man['output_instance_id'],output_solver,results,mapping['exclusions'])
    result=finding(complete,'All required printed components have valid prescribed-load PASS certificates for both signs.'if complete else'No valid component exceedance found. Whole-drivetrain certificate is rejected because numerical errors or unverified zero-load exclusions remain; this is not a strength failure.',model_strength_verdict='PASS'if complete else None,load_path_coverage_complete=complete,component_results=results,exclusions=mapping['exclusions'],elapsed_seconds=time.monotonic()-t)
    write(out/'result.json',result);write(out/'status.json',{'status':'COMPLETE','verdict':'PASS'if complete else'BENCHMARK_REJECTION','strength_verdict':'PASS'if complete else None});return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('mapping',type=Path);p.add_argument('output',type=Path);a=p.parse_args();execute(a.run,a.mapping,a.output)
