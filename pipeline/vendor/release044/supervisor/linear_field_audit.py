"""Independent displacement-gradient audit copied from the named baseline audit.
No production stress recovery or response cache is used.
"""
import math,hashlib
import numpy as np
from config import MATERIALS
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for block in iter(lambda:f.read(4194304),b""):h.update(block)
 return h.hexdigest()

def independent_field_check(path,material,summary):
 # Independent tensor calculation from saved displacement gradients, using no
 # production stress-recovery function or condensation response cache.
 mat=MATERIALS[material];mu=mat['E']/(2*(1+mat['nu']));lam=mat['E']*mat['nu']/((1+mat['nu'])*(1-2*mat['nu']))
 with np.load(path,allow_pickle=False) as z:
  xyz=z['xyz'];tets=z['tets'];u=z['displacement_mm'];saved=z['stress_MPa'];svm=z['von_mises_MPa'];su=z['utilization'];sp=z['principal_MPa']
  assert tets.dtype.kind in 'iu' and np.min(tets)>=0 and np.max(tets)<len(xyz)
  assert u.shape==xyz.shape and saved.shape==(len(tets),6) and sp.shape==(len(tets),3)
  maximum_error=0.;derived_peak=0.;stress_peak=0.
  for i in range(0,len(tets),4096):
   idx=tets[i:i+4096];pts=xyz[idx];A=np.concatenate((np.ones((len(idx),4,1)),pts),axis=2)
   gradients=np.linalg.inv(A)[:,1:,:].transpose(0,2,1)
   displacement_gradient=np.einsum('eni,enj->eij',u[idx],gradients)
   strain=.5*(displacement_gradient+displacement_gradient.transpose(0,2,1))
   tensor=2*mu*strain+lam*np.trace(strain,axis1=1,axis2=2)[:,None,None]*np.eye(3)
   stress=np.stack((tensor[:,0,0],tensor[:,1,1],tensor[:,2,2],tensor[:,0,1],tensor[:,0,2],tensor[:,1,2]),axis=1)
   principal=np.linalg.eigvalsh(tensor)
   deviator=tensor-np.trace(tensor,axis1=1,axis2=2)[:,None,None]*np.eye(3)/3
   vm=np.sqrt(1.5*np.sum(deviator*deviator,axis=(1,2)))
   util=vm/mat['von_mises'] if 'von_mises' in mat else np.maximum.reduce([np.maximum(principal[:,2],0)/mat['tension'],np.maximum(-principal[:,0],0)/mat['compression'],(principal[:,2]-principal[:,0])/(2*mat['shear'])])
   err=float(np.max(abs(stress-saved[i:i+4096])));maximum_error=max(maximum_error,err)
   assert np.allclose(stress,saved[i:i+4096],rtol=1e-7,atol=2e-7),(path,err)
   assert np.allclose(principal,sp[i:i+4096],rtol=1e-7,atol=2e-7)
   assert np.allclose(vm,svm[i:i+4096],rtol=1e-7,atol=2e-7)
   assert np.allclose(util,su[i:i+4096],rtol=1e-7,atol=2e-8)
   derived_peak=max(derived_peak,float(util.max()));stress_peak=max(stress_peak,float(vm.max()))
  assert math.isclose(derived_peak,summary['max_utilization'],rel_tol=1e-7,abs_tol=1e-8)
  return dict(max_stress_discrepancy_MPa=maximum_error,independent_peak_utilization=derived_peak,independent_peak_VM_MPa=stress_peak,field_sha256=sha(path))
