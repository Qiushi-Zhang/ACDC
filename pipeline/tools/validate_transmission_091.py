import sys,json
from pathlib import Path
import numpy as np
from unittest.mock import patch
from scipy.optimize import OptimizeResult
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'vendor/release044/evaluator/engine'))
from transmission_model import solve
import contact_linear_program as lp
A=np.eye(6)[:5];matrix={'bodies':['rotor'],'length_scale_mm':1,'equalities':A.tolist(),'unilateral_rows':[]};rows=[]
r=solve(matrix,[],'rotor','rotor');assert r['status']=='COMPLETE' and r['input_output_ratio_interval']==[1.,1.];rows.append('unique_motion')
r=solve(dict(matrix,equalities=np.eye(6).tolist()),[],'rotor','rotor');assert r['status']=='PHYSICAL_NO';rows.append('locked_output')
r=solve({'bodies':['output','motor'],'length_scale_mm':1,'equalities':[],'unilateral_rows':[]},[],'output','motor',ratio_only=True);assert r['input_output_ratio_interval']==[None,None];rows.append('verified_unbounded_motion')
real=lp.linprog;calls=[]
def fail_first(*args,**kwargs):
 calls.append(kwargs.get('method'))
 if len(calls)==1:return OptimizeResult(status=4,x=None,message='injected unknown')
 return real(*args,**kwargs)
with patch.object(lp,'linprog',side_effect=fail_first):
 r=solve(matrix,[],'rotor','rotor',ratio_only=True);assert r['status']=='COMPLETE' and calls[:2]==['highs','highs-ds'];rows.append('unknown_status_recovered_and_checked')
with patch.object(lp,'linprog',return_value=OptimizeResult(status=4,x=None,message='persistent failure')):
 try:solve(matrix,[],'rotor','rotor',ratio_only=True)
 except ArithmeticError:rows.append('persistent_error_preserved')
 else:raise AssertionError('Failure hidden')
Path(sys.argv[1]).write_text(json.dumps(rows,indent=2));print('PASS',len(rows))
