"""Initialize evaluation files and calculate scores mechanically; never invent evidence."""
import argparse,json
from pathlib import Path
WEIGHTS={'FR-02':9,'FR-03':9,'FR-04':9,'HC-02':6.2,'HC-03':6.2,'HC-04':6.2,'HC-05':6.2,'HC-06':6.2,'AS-01':10,'MF-01':10,'RS-01':0,'SRC-01':0,'FIT-01':0}

def write(p,x):p.write_text(json.dumps(x,indent=2))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['init','score','finish']);ap.add_argument('directory');a=ap.parse_args();p=Path(a.directory);p.mkdir(parents=True,exist_ok=True)
    if a.action=='init':
        if (p/'eval_result.json').exists():raise SystemExit('Already initialized; do not overwrite evidence')
        rows=[{'id':k,'status':'FAIL','finding_code':'benchmark_rejection','score_contribution':0,'evidence':'Not yet checked','reason':'Not yet checked; replace with actual evidence.'} for k in WEIGHTS]
        rows += [{'id':k,'status':'FAIL','score_contribution':0,'evidence':'Not yet checked','reason':'Measurement not yet established'} for k in ['SO-MASS','SO-DIAMETER','SO-HEIGHT','SO-INERTIA']]
        write(p/'eval_result.json',{'score':0,'criteria':rows,'measurements':{},'scoped_feasible':False,'evidence_files':[]})
        for name,method in [('inertia_result.json','nominal-output-energy-inertia-v1'),('procurement_result.json','linked-purchase-bom-v1'),('fit_result.json','nozzle-aware-fit-v1')]:
            write(p/name,{'method':method,'status':'FAIL','finding_code':'benchmark_rejection','reason':'Not yet checked; replace with actual result','evidence_files':[]})
        write(p/'assembly_result.json',{'status':'FAIL','checks':{f'A{i}':{'status':'FAIL','evidence':'Not yet checked'} for i in range(1,6)},'diagnostic_coverage':0})
        write(p/'torque_result.json',{'status':'FAIL','finding_code':'benchmark_rejection','method':'fixed-resolution-linear-part-FEM-v1','target_reached':False,'component_results':[],'coverage':[],'load_path_coverage_complete':False,'reason':'No valid model certificate yet'})
        write(p/'rotational_support_result.json',{'method':'nominal-bearing-support-v1','status':'FAIL','finding_code':'benchmark_rejection','checks':{f'R{i}':{'status':'FAIL','finding_code':'benchmark_rejection','evidence':'Not yet checked; replace with measured evidence or concrete rejection'} for i in range(1,7)},'joint_results':[],'occurrence_coverage':{},'evidence_files':[],'limitations':[]})
        write(p/'analysis_setup.json',{'method':'fixed-resolution-linear-part-FEM-v1','assumptions_file':'/inputs/fast_fem_protocol.md','load_table':[]})
        write(p/'manufacturing_result.json',{'status':'FAIL','reason':'Not yet checked','parts':[]})
        (p/'evaluation_report.md').write_text('# Evaluation in progress\n\nReplace with evidence-supported findings before submission.\n')
        (p/'feedback.txt').write_text('Evaluation in progress; no engineering finding yet.\n')
        (p/'assembly_guide.md').write_text('# Assembly procedure\n\nCopy and verify the submitted procedure or reconstruct a viable one.\n')
        write(p/'assembly_plan.json',{'status':'not_yet_checked','operations':[]})
    else:
        r=json.loads((p/'eval_result.json').read_text());total=0;complete=True
        contract=Path('/inputs/contract.json');incomplete=contract.exists() and not json.loads(contract.read_text()).get('submission_complete',True)
        for c in r['criteria']:
            if incomplete:c.update(status='FAIL',score_contribution=0)
            elif c['id'] in WEIGHTS:c['score_contribution']=WEIGHTS[c['id']] if c['status']=='PASS' else 0
            elif c['id']=='SO-INERTIA':
                c['score_contribution']=10/(1+r['measurements']['J_output_kg_m2']/1e-4) if c['status']=='PASS' else 0
            else:
                key,upper,span,w={'SO-MASS':('mass_g',281,150,4),'SO-DIAMETER':('diameter_mm',70,14,4),'SO-HEIGHT':('height_mm',50,19.3,4)}[c['id']]
                c['score_contribution']=w*min(1,max(0,(upper-r['measurements'][key])/span)) if c['status']=='PASS' else 0
            complete &= c['status']=='PASS';total+=c['score_contribution']
        r['score_calculation']=' + '.join(str(c['score_contribution']) for c in r['criteria'])+' = '+str(total)+' / 100. Binary gates SRC-01/FIT-01/RS-01 carry zero points and determine feasibility. Inertia: 10/(1+J/0.0001); mass/diameter/height: 4/4/4 points.'
        r.update(score=total,scoped_feasible=bool(complete),scoring_version='weights-20261117-mass4-diameter4-height4');write(p/'eval_result.json',r);print(json.dumps({'score':total,'scoped_feasible':complete}))
        if a.action=='finish':
            for c in r['criteria']:
                if not c.get('evidence') or 'not yet checked' in str(c).lower():raise ValueError('Unfinished criterion '+c['id'])
            lines=['# Independent gearbox evaluation','',f"Score: {total:.6f}/100. Scoped feasible: {bool(complete)}.",'',
                   '| Criterion | Status | Points | Finding |','|---|---|---:|---|']
            for c in r['criteria']:lines.append('| '+c['id']+' | '+c['status']+' | '+str(c['score_contribution'])+' | '+c.get('finding_code','measurement')+' |')
            lines+=['',r['score_calculation'],'']
            for c in r['criteria']:lines += ['## '+c['id'],str(c.get('reason','')),str(c['evidence']),'']
            for field in ('measurements','assumptions','limitations','improvement_priorities'):
                lines+=['## '+field.replace('_',' ').title(),json.dumps(r.get(field,{} if field=='measurements' else []),indent=2),'']
            lines+=['## Evidence',*['- '+str(x) for x in r.get('evidence_files',[])],'',
                    'Results concern frozen nominal models. Missing evidence/benchmark rejection is not demonstrated physical failure. No physical smoothness, calibration, lifetime or acceleration validation was performed.']
            (p/'evaluation_report.md').write_text('\n'.join(lines)+'\n')
            feedback=[f"Score {total:.6f}/100; scoped feasible={bool(complete)}. Improve feasibility first, then score."]
            feedback += [c['id']+': '+c['status']+' — '+str(c.get('reason',''))+' Evidence: '+str(c['evidence']) for c in r['criteria']]
            feedback += ['Priorities: '+json.dumps(r.get('improvement_priorities',[])), 'Full evidence and limitations: evaluation_report.md and structured check reports.']
            (p/'feedback.txt').write_text('\n'.join(feedback)+'\n')
if __name__=='__main__':main()
