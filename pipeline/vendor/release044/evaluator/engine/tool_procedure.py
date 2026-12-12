"""Pure continuity admission for the published entry/work/withdrawal convention."""
import math
from assembly_contract import vec

def working_path(op):
 entry=op['tool_tip_path'];path=op['translation_path']
 return [[entry[-1][k]+p[k]-path[0][k] for k in range(3)] for p in path]

def continuity_issue(op):
 if op.get('process_type') not in ('fasten','insert_install','insert_remove'):return None
 keys=('tool_tip_path','tool_withdrawal_tip_path','translation_path')
 if any(not isinstance(op.get(k),list) or len(op[k])<2 or not all(vec(p) for p in op[k]) for k in keys):return None # structural validation reports malformed fields
 work=working_path(op);actual=op['tool_withdrawal_tip_path'][0]
 if math.dist(work[-1],actual)>1e-7:
  return dict(reason='Discontinuous declared tool procedure: withdrawal must start at the work endpoint; work starts at tool_tip_path[-1] and follows translation_path displacement',expected_withdrawal_start_mm=work[-1],submitted_withdrawal_start_mm=actual,working_path_mm=work)
 return None
