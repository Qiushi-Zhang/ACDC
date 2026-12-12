"""Export/validate agent requests against current worker CAD measurements.

Usage: model_cli.py CAD_DIRECTORY NEW_OUTPUT [--proposals FILE]
Proposals are a JSON object with exactly keys '1' and '-1'. This utility does
not accept a model as a geometry certificate and does not award a score.
"""
import argparse,json
from pathlib import Path
from general_model import for_experiment,request,parse_proposal,digest

def run(cad,out,proposals=None):
    out.mkdir(parents=True,exist_ok=False)
    data=json.loads((cad/'extraction.json').read_text());stops=json.loads((cad/'shoulders.json').read_text())
    supplied=parse_proposal(proposals.read_text()) if proposals else {}
    if proposals and set(supplied)!={'1','-1'}:raise ValueError('Both signed model proposals are required')
    hashes={}
    for sign in (1,-1):
        problem,model,_,_=for_experiment(data,stops,sign,supplied.get(str(sign)))
        for name,value in [('request',request(problem)),('model',model)]:
            (out/(name+'_'+str(sign)+'.json')).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
        hashes[str(sign)]=digest(model)
    (out/'result.json').write_text(json.dumps(dict(status='VALIDATED_MODELS',model_hashes=hashes,
        solver_executed=False,physical_strength_verdict=None,score=None),indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cad',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--proposals',type=Path);a=p.parse_args();run(a.cad,a.output,a.proposals)
