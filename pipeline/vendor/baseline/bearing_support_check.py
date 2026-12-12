"""Standalone nominal bearing support, using original CAD and explicit relations.

Run under the pinned CAD interpreter, or through common.command(..., cad=True).
Never overwrites prior evidence. No services, external model or designer code.
"""
import argparse,json,time
from pathlib import Path
from common import ROOT,read,write,sha

FILES=('assembly.step','design_manifest.json','rotational_support.json',
       'structural_interfaces.json','fit_table.json')

def run(source,output):
    source=Path(source).resolve();output=Path(output).resolve()
    if output.exists():raise ValueError('Use a new output directory; preserve all attempts')
    output.mkdir(parents=True)
    started=time.monotonic()
    hashes={n:sha(source/n) for n in FILES if (source/n).exists()}
    code={str(p.relative_to(ROOT)):sha(p) for p in sorted(ROOT.rglob('*'))
          if p.is_file() and '__pycache__'not in p.parts and p.name!='release_manifest.json'}
    provenance=dict(source=str(source),input_hashes=hashes,code_hashes=code,
                    method='nominal-bearing-support-v2',model_calls=0,model_tokens=0,
                    previous_evaluation_results_used=False,submitted_code_executed=False)
    write(output/'provenance.json',provenance)
    try:
        from bearing_nominal_cad import measure
        from bearing_nominal import evaluate
        geometry=measure(source);write(output/'measurements.json',geometry)
        result=evaluate(read(source/'design_manifest.json'),read(source/'rotational_support.json'),
                        read(source/'structural_interfaces.json'),geometry)
    except Exception as exc:
        result=dict(status='UNRESOLVED',finding_code='implementation_or_input_error',
                    reason=str(exc),error_type=type(exc).__name__,agent_requests=[])
    unchanged=all(sha(source/n)==v for n,v in hashes.items())
    if not unchanged:result.update(status='UNRESOLVED',finding_code='input_changed',reason='Source changed during check')
    result.update(criterion='RS-01',elapsed_seconds=time.monotonic()-started,
                  source_unchanged=unchanged,input_hashes=hashes,
                  evidence_files=['measurements.json','provenance.json'])
    write(output/'result.json',result)
    write(output/'agent_requests.json',result.get('agent_requests',[]))
    write(output/'status.json',dict(status='COMPLETE',criterion_status=result['status']))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    r=run(a.source,a.output)
    print(json.dumps({k:r[k] for k in ['status','finding_code','elapsed_seconds']}))
