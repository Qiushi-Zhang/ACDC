"""Numerical positive/negative stationary-subset fixtures in pinned runtime."""
import sys
from pathlib import Path
import numpy as np
p=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(p/'vendor/release044/evaluator/engine'),str(p/'vendor/baseline')]
from support_network import Network
from stationary_certificate import certificate, sufficient

def network(locks):
    n=Network({'base':[0,0,0],'ring':[0,0,10],'unrelated':[40,0,0]})
    n.joint('base',None,[0,0,1],[0,0,0],['tx','ty','tz','rx','ry','rz'],'ground')
    n.joint('ring','base',[0,0,1],[0,0,10],locks,'measured')
    return n

all_locks=['tx','ty','tz','rx','ry','rz']
n=network(all_locks);proof=certificate(n,['base','ring'],'base')
assert sufficient(proof,{'base','ring'},'base') and proof['matrix']['nullity']==6
# Independent matrix rank/reconstruction check, with a freely moving other body.
a=np.array(proof['matrix']['equalities']);assert np.linalg.matrix_rank(a)==12
for missing in all_locks:
    n=network([k for k in all_locks if k!=missing]);q=certificate(n,['ring'],'base')
    assert q['status']=='INCONCLUSIVE' and not sufficient(q,{'ring'},'base'),missing
# Required spin remains free: never interpreted as a complete restraint proof.
n=network(all_locks[:-1]);assert certificate(n,['ring'],'base')['status']=='INCONCLUSIVE'
# Add unrelated constraints: prior immobility remains sufficient.
n=network(all_locks);n.joint('unrelated','ring',[0,0,1],[40,0,0],['tx'],'extra')
assert sufficient(certificate(n,['ring'],'base'),{'ring'},'base')
# Rank ambiguity and numerical faults must propagate, never manufacture credit.
n=network(all_locks);n.eq.append(n.row('unrelated',None,[1,0,0],[40,0,0])*1e-9)
try:certificate(n,['ring'],'base')
except ArithmeticError:pass
else:raise AssertionError('Near-boundary rank was accepted')
print('PASS: fixed subset, all six missing freedoms, free spin, monotonic extra constraints, ambiguous rank')
