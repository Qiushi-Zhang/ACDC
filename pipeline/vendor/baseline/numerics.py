"""Geometry-verified kinematics, nominal energy, constraints, and score inputs."""
import math,csv,sys
import numpy as np
from fractions import Fraction
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'helpers'))
import inertia,rotation_support
from common import read,write,finding,DENSITIES

def groups(rs):
    return {k:(v if isinstance(v,list) else v.get('instances',v.get('members',[])))for k,v in rs['rigid_groups'].items()}
def owner_of(id,gs):
    matches=[k for k,v in gs.items()if id in v]
    if len(matches)!=1:raise ValueError('Missing/duplicate owner group '+id)
    return matches[0]
def same_nominal_owner(a,b,rs=None):
    if a==b:return True
    if rs is None:return False
    gs=groups(rs)
    left=[g for g,v in gs.items() if a in v];right=[g for g,v in gs.items() if b in v]
    return len(left)==len(right)==1 and left==right

def kinematics(man,measurements,parts,rs=None):
    stages=[];valid=True
    for raw in measurements:
        s=raw['declared'];expected=s.get('teeth',{'sun':s.get('sun_teeth'),'planet':s.get('planet_teeth'),'ring':s.get('ring_teeth')});good=True;errors=[]
        for r in raw['measurements']:
            if r.get('teeth')!=expected[r['role']]:good=False;errors.append('Section tooth count mismatch '+r['instance_id'])
            pitch=expected[r['role']]*s['module_mm']/2
            if not r.get('rmin',float('inf'))<pitch<r.get('rmax',-float('inf')):good=False;errors.append('Pitch circle outside measured tooth radial range '+r['instance_id'])
        t={role:next((r.get('teeth')for r in raw['measurements']if r['role']==role),None)for role in ['sun','planet','ring']}
        if any(x is None for x in t.values()):stages.append(dict(valid=False,errors=errors));valid=False;continue
        if t['ring']!=t['sun']+2*t['planet']:good=False;errors.append('Pitch geometry closure')
        center_radius=(t['sun']+t['planet'])*s['module_mm']/2
        for r in raw['measurements']:
            if r['role']=='planet' and abs(math.hypot(*r['axis_xy_mm'])-center_radius)>.03:good=False;errors.append('Actual center spacing mismatch')
        stages.append(dict(valid=good,errors=errors,sun=s['sun'],ring=s['ring'],carrier=s['carrier'],planets=s['planets'],teeth=t,module_mm=s['module_mm'],ratio=Fraction(t['sun']+t['ring'],t['sun']),pressure_angle_deg=s.get('pressure_angle_deg',20),center_radius_mm=center_radius,measurements=raw['measurements']))
        valid &=good
    ratio=math.prod(x['ratio']for x in stages if 'ratio'in x)
    if len(stages)!=2 or not same_nominal_owner(stages[0].get('carrier'),stages[1].get('sun'),rs):valid=False
    tc=1910.;speed=Fraction(1);motion={};loads=[]
    for s in reversed(stages):
        if not s.get('valid'):continue
        i=s['ratio'];ns=s['teeth']['sun'];np=s['teeth']['planet'];rs=ns*s['module_mm']/2;n=len(s['planets']);ts=tc/float(i);ft=ts/(n*rs);fr=ft*math.tan(math.radians(s['pressure_angle_deg']));ws=speed*i;wp=speed-Fraction(ns,np)*(ws-speed)
        motion[s['carrier']]={'spin':speed,'orbit':Fraction(0),'xy':[0.,0.]};motion[s['sun']]={'spin':ws,'orbit':Fraction(0),'xy':[0.,0.]};motion[s['ring']]={'spin':Fraction(0),'orbit':Fraction(0),'xy':[0.,0.]}
        pins=[]
        for id in s['planets']:
            r=next(x for x in s['measurements']if x['instance_id']==id);xy=r['axis_xy_mm'];rr=math.hypot(*xy);tangent=[-xy[1]/rr,xy[0]/rr,0.];motion[id]={'spin':wp,'orbit':speed,'xy':xy}
            pins.append(dict(planet=id,axis_xy_mm=xy,pin_force_N=[2*ft*v for v in tangent],gear_plane_z_mm=r.get('tooth_load_plane_z_mm',r['z_mm'])))
        moment=sum(x['axis_xy_mm'][0]*x['pin_force_N'][1]-x['axis_xy_mm'][1]*x['pin_force_N'][0]for x in pins)
        if abs(moment-tc)>tc*1e-5:valid=False
        loads.append(dict(carrier=s['carrier'],sun=s['sun'],ring=s['ring'],Tc_Nmm=tc,Ts_Nmm=ts,Tr_Nmm=tc-ts,Ft_N=ft,Fr_N=fr,pins=pins,pin_resultant_moment_Nmm=moment));tc=ts;speed=ws
    serial=[]
    for s in stages:serial.append({**s,'ratio':str(s.get('ratio'))})
    return dict(valid=bool(valid),ratio=str(ratio),ratio_float=float(ratio),stages=serial,loads=loads,motion={k:{'spin':str(v['spin']),'orbit':str(v['orbit']),'xy':v['xy']}for k,v in motion.items()},equations=['i=1+Nr/Ns','wp=wc-(Ns/Np)*(ws-wc)','Ts=Tc/i; Tr=Tc-Ts; Ft=Ts/(n*rs); Fr=Ft*tan(alpha)','pin force=2Ft tangent; sum moments=Tc'],limitations=['Fixed-ring, sun-input, carrier-output, two sequential stages; other mechanisms require a validated adapter','Pressure angle documented by designer, 20deg fallback; no friction/contact compliance'])
def support(rs,measurements,man):
    gs=groups(rs);bs={b['bearing_id']:b for b in measurements};out=[];moving_required={s[k]for s in man['stages']for k in ['sun','carrier']}|{p for s in man['stages']for p in s['planets']};covered=set()
    # Derive joint grouping from ring ownership, rather than trusting rank_claim.
    pairs={}
    for b in measurements:
        rings=b['rings']
        if len(rings)!=2:continue
        a=rings['inner_ring']['owner'];c=rings['outer_ring']['owner'];pairs.setdefault(tuple(sorted([a,c])),[]).append(b)
    for pair,bearings in sorted(pairs.items()):
        supports=[];details=[]
        for b in bearings:
            inn=b['rings']['inner_ring'];outer=b['rings']['outer_ring'];coax=math.dist(inn['axis_xy_mm'],outer['axis_xy_mm'])<1e-5
            seated=all(bool(r['seat_contacts'])for r in [inn,outer]);ax=all(all(r['axial_stops'].get(str(sign))for sign in [-1,1])for r in [inn,outer])
            supports.append(dict(bearing_id=b['bearing_id'],type='single_row_deep_groove',z_mm=inn['plane_z_mm'],bilateral_axial_location=ax))
            details.append(dict(bearing_id=b['bearing_id'],coaxial=coax,seats_present=seated,bilateral_stops_verified=ax,ring_evidence=b['rings']))
        spec={'joint_id':'--'.join(pair),'supports':supports};rank=rotation_support.analyze(spec)
        # An optimistic bilateral axial row bounds the best possible rank and
        # proves single-plane tilt deficiency without assumptions about friction.
        optimistic=rotation_support.analyze({'joint_id':spec['joint_id'],'supports':[{**s,'bilateral_axial_location':True}for s in supports]})
        ok=rank['status']=='PASS' and all(d['coaxial']and d['seats_present']for d in details)
        out.append(dict(groups=pair,rank=rank,optimistic_rank=optimistic['rank'],spec=spec,**finding(ok,'Measured bearing planes and direct bilateral ring-stop geometry; unsupported retention is not inferred from a line fit.',demonstrated=optimistic['rank']<5),bearings=details))
        for g in pair:covered.update(set(gs[g])&moving_required)
    # Supplied motor's internal joint is the only explicitly idealized exemption.
    motor_groups=[g for g,ids in gs.items()if any('MOTOR_ROTOR'in x.get('roles',[])and x['instance_id']in ids for x in man['instances'])]
    for g in motor_groups:covered.update(set(gs[g])&moving_required)
    missing=sorted(moving_required-covered)
    geometry_complete=bool(measurements) and all(set(b['rings'])=={'inner_ring','outer_ring'} for b in measurements)
    if not pairs:return dict(method='programmatic-ring-seat-and-constraint-v1',**finding(False,'No complete measured bearing-ring pair; support cannot be certified from absent ring evidence'),joints=[],required_moving_parts=sorted(moving_required),not_covered=sorted(moving_required),coverage_complete=False,geometry_complete=False)
    # Solve the support network as a whole. Two output bearings can be attached
    # to DIFFERENT grounded groups; testing each pair in isolation would falsely
    # call the output unsupported. Child planet bearings cannot provide a ground.
    names=sorted({r['owner']for b in measurements for r in b['rings'].values()});index={g:5*i for i,g in enumerate(names)}
    grounded=set(motor_groups)
    for g,ids in gs.items():
        if any('MOTOR_FIXED'in x.get('roles',[])and x['instance_id']in ids for x in man['instances']):grounded.add(g)
    def network(optimistic):
        rows=[]
        for g in grounded&set(names):
            for k in range(5):r=np.zeros(5*len(names));r[index[g]+k]=1;rows.append(r)
        for b in measurements:
            if len(b['rings'])!=2:continue
            inn=b['rings']['inner_ring'];outer=b['rings']['outer_ring'];a=inn['owner'];c=outer['owner'];z=inn['plane_z_mm']/100
            for local in [[1,0,0,0,z],[0,1,0,-z,0]]:
                r=np.zeros(5*len(names));r[index[a]:index[a]+5]=local;r[index[c]:index[c]+5]-=local;rows.append(r)
            if optimistic or all(all(ring['axial_stops'].get(str(sign))for sign in [-1,1])for ring in [inn,outer]):
                r=np.zeros(5*len(names));r[index[a]+2]=1;r[index[c]+2]-=1;rows.append(r)
        matrix=np.array(rows).reshape((-1,5*len(names)));_,sv,vh=np.linalg.svd(matrix,full_matrices=True);rank=int(np.sum(sv>1e-9));null=vh[rank:].T
        return dict(rank=rank,unwanted_dof=5*len(names)-rank,group_free_modes={g:int(np.linalg.matrix_rank(null[index[g]:index[g]+5],tol=1e-8)) if null.shape[1]else 0 for g in names},matrix=matrix.tolist(),grounded=sorted(grounded),interpretation='Intended Z rotations held fixed only while testing for unwanted translations/tilts; bearing forces do not borrow tooth-contact constraints')
    actual=network(False);upper=network(True);demonstrated=geometry_complete and upper['unwanted_dof']>0
    return dict(method='programmatic-ring-seat-and-constraint-v1',**finding(geometry_complete and actual['unwanted_dof']==0 and not missing and all(d['coaxial']and d['seats_present']for j in out for d in j['bearings']),'Global bearing support network checked; direct bilateral stops verified separately from an optimistic all-axial-restraints bound.',demonstrated),joints=out,global_constraints=actual,optimistic_global_constraints=upper,required_moving_parts=sorted(moving_required),not_covered=missing,coverage_complete=not missing and geometry_complete,geometry_complete=geometry_complete,limitations=['Ideal single-row bearing constraint model; alternate bearing types need catalog-backed adapter','Direct-stop test is sufficient, not exhaustive for compound axial stacks','Full motion clearance and installation are reported separately; no physical friction claim'])
def nominal_inertia(man,rs,kin,inventory):
    gs=groups(rs);parts={p['instance_id']:p for p in inventory['parts']};meta={x['instance_id']:x for x in man['instances']};gm={};errors=[]
    if not kin['valid']:
        return {'output_axis_xy_mm':[0,0],'occurrences':[]},finding(False,'No verified kinematic map; nominal inertia cannot be certified')
    for id,m in kin['motion'].items():
        g=owner_of(id,gs)
        if g in gm and gm[g]!=m:errors.append('Inconsistent rigid motion '+g)
        gm[g]=m
    for g,ids in gs.items():
        if g not in gm and any('MOTOR_FIXED'in meta.get(id,{}).get('roles',[])for id in ids):gm[g]={'spin':'0','orbit':'0','xy':[0,0]}
    bearings={id:(b,side)for b in rs['bearings']for side,id in [('inner',b['inner_ring']['instance']),('outer',b['outer_ring']['instance'])]}
    cores={id:b for b in rs['bearings']for id in b['solids']if id not in bearings}
    rows=[]
    def alloc(m,f=1):return dict(fraction=f,spin_per_output=float(Fraction(m['spin'])),orbit_per_output=float(Fraction(m['orbit'])),axis_xy_mm=m['xy'],motion_evidence='Program-derived Willis rates and measured ring/seat mapping; nominal intended ownership, not proof of retention.')
    for id,p in parts.items():
        me=meta[id];role=me.get('roles',[]);mat=me['material'];row={'instance_id':id}
        if mat=='supplied_motor' or any(x.startswith('MOTOR_')for x in role):row.update(category='supplied_motor',exclusion_evidence='Supplied motor excluded by protocol',nominal_motion=gm.get(owner_of(id,gs)));rows.append(row);continue
        if id in cores:
            b=cores[id];a=[]
            for side in ['inner_ring','outer_ring']:
                group=b[side]['owner_group']
                if group not in gm:errors.append('No motion for group '+group);continue
                m=gm[group].copy();m['xy']=b.get('axis_xy_mm',p['center_mm'][:2]) if Fraction(m['orbit']) else [0,0];a.append(alloc(m,.5))
            row.update(category='bearing_internals',material=mat,allocations=a)
        else:
            g=owner_of(id,gs)
            if g not in gm:errors.append('No motion for group '+g);continue
            m=gm[g].copy()
            if Fraction(m['spin'])==0 and Fraction(m['orbit'])==0:row.update(category='fixed',exclusion_evidence='Group fixed under verified nominal kinematic map')
            else:
                cat='bearing_ring' if id in bearings else 'gear' if any('SUN'in x or 'PLANET'in x for x in role) else 'output' if id==man['output_instance_id'] else 'carrier' if any('CARRIER'in x for x in role) else 'shaft' if 'SHAFT'in role else 'hardware'
                row.update(category=cat,material=mat,allocations=[alloc(m)])
        rows.append(row)
    mapping=dict(output_axis_xy_mm=[0,0],occurrences=rows)
    if errors:return mapping,finding(False,'; '.join(errors))
    result=inertia.calculate(inventory,mapping);result.update(nominal_ownership_only=True,kinematics_verified=kin['valid'],limitations=result['limitations']+['Uniform rule for both designs: nominal intended ownership may be scored even when support/retention fails separately. This is not verified physical inertia of a freely floating assembly.'])
    if not kin['valid']:result.update(status='FAIL',score_contribution=0,finding_code='missing_evidence')
    return mapping,result
def fits(rows,man):
    materials={r['instance_id']:r['material']for r in man['instances']}
    roles={r['instance_id']:set(r.get('roles',[])) for r in man['instances']}
    results=[]
    for r in rows:
        if 'error'in r:results.append(dict(interface_id=r['interface_id'],**finding(False,r['error'])));continue
        src=r['submitted'];clearance=r['diametral_clearance_mm'];press=src.get('press_fit') is True or 'press'in src.get('type','').lower() or clearance<-1e-5
        thread_overlap=clearance<-1e-5 and any(roles.get(src.get(k),set()) & {'INSERT','FASTENER'} for k in ['hole_occurrence','shaft_occurrence'])
        # A nominal thread envelope is not a smooth interference cylinder.
        # The role does not grant PASS: independent thread evidence is needed.
        if thread_overlap:press=False
        tests=[]
        if thread_overlap:
            tests.append(finding(False,'Overlapping threaded hardware envelopes require the nominal thread/insert certificate; smooth press-fit stress is inapplicable',
                                 required_process='thread_or_insert_installation',smooth_press_model_applied=False))
        wall=r['wall_witness_min_mm'];entry=any(c['axial_mm']>=.16-1e-6 and c['radial_mm']>0 for c in r['entry_cones'])
        structural=src.get('hole_occurrence')
        printed_hole=materials.get(src.get('hole_occurrence'))=='PLA'
        if printed_hole:
            thin=wall is not None and wall<.8-1e-5
            certified=r.get('wall_pass_certified',False) and r.get('wall_certificate',{}).get('certified',False)
            tests.append(finding(certified and not thin,'Full required radial shell contained in actual seat CAD' if certified and not thin else 'Thin-wall witness or missing full-land thickness certificate',thin,wall_witness_min_mm=wall,certificate=r.get('wall_certificate')))

        if press:tests.append(finding(entry,'Measured press-fit entry and positive seat land',not entry));tests.append(finding(r['seat_land_mm']>0,'Measured seat length',True))
        if 'running'in src.get('type','').lower() or 'sliding'in src.get('type','').lower():tests.append(finding(clearance>1e-5,'Measured diametral running clearance %.6g mm'%clearance,clearance<=1e-5))
        pressure=None
        # Fixed nominal thick-cylinder elastic installation screen, using actual
        # hole radius and a measured wall witness. Non-axisymmetric walls require
        # explicit limitation rather than calling this exact press stress.
        if press and clearance<0 and printed_hole and (certified or (wall is not None and wall>0)):
            a=r['hole_diameter_mm']/2;installation_wall=(min(wall,.8) if wall is not None and wall>0 else .8) if certified else wall;b=a+installation_wall;strain=-clearance/r['hole_diameter_mm'];factor=(b*b+a*a)/(b*b-a*a);pressure=2000*strain/(factor+.35);hoop=pressure*factor
            tests.append(finding(hoop<=12,'Nominal Lamé installation hoop screen %.6g MPa versus12 MPa'%hoop,hoop>12,hoop_MPa=hoop,pressure_MPa=pressure,model='Conservative local cylindrical wall surrogate; irregular wall stress is approximate'))
        claimed=src.get('cad_offset_mm');tests.append(finding(claimed is None or abs(claimed-clearance)<.02,'Declared offset compared with actual diametral clearance'))
        results.append(dict(interface_id=r['interface_id'],**finding(all(t['status']=='PASS'for t in tests),'Measured cylindrical fit, offset, entry, wall and installation screens',any(t['finding_code']=='demonstrated_failure'for t in tests)),tests=tests,measured=r))
    return dict(method='programmatic-fit-screen-v1',**finding(bool(results)and all(r['status']=='PASS'for r in results),'All submitted interfaces processed; geometric undeclared-interface coverage audited separately',any(r['finding_code']=='demonstrated_failure'for r in results)),interfaces=results,limitations=['Finite radial rays supply failure witnesses; positive wall certification requires full annular-shell containment on the selected seat land','Printer tolerance is not calibrated; nozzle diameter is not a universal dimensional correction'])
