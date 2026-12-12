"""Global rigid-body support with bilateral joints and unilateral axial stops.

LP witnesses are motions in the published infinitesimal nominal model, not a
finite assembly/disassembly trajectory. No graph reachability grants rigidity.
"""
import numpy as np
from scipy.optimize import linprog
from bearing_nominal_network import basis,DOFS


class MotionNumericalGap(ArithmeticError):
 """The declared model did not supply a reliable numerical motion decision."""


class Network:
 def __init__(self,centers):
  self.centers={n:np.asarray(c,float) for n,c in centers.items()}
  self.names=sorted(centers);self.idx={n:6*i for i,n in enumerate(self.names)};self.size=6*len(self.names)
  origin=np.mean(list(self.centers.values()),axis=0)
  self.scale=max([1.]+[float(np.linalg.norm(c-origin)) for c in self.centers.values()])
  self.eq=[];self.ub=[];self.labels=[];self.planar_patches=[]
 def row(self,a,b,direction,point,angular=False):
  direction=np.asarray(direction);point=np.asarray(point);out=np.zeros(self.size)
  for n,sign in [(a,1),(b,-1)]:
   if n is None:continue
   i=self.idx[n]
   if angular:out[i+3:i+6]+=sign*direction
   else:
    out[i:i+3]+=sign*direction
    out[i+3:i+6]+=sign*np.cross((point-self.centers[n])/self.scale,direction)
  return out
 def joint(self,a,b,axis,point,locks,label):
  dirs=basis(axis)
  for d in locks:
   i=DOFS.index(d);self.eq.append(self.row(a,b,dirs[i%3],point,i>=3));self.labels.append(label+':'+d)
 def null(self):
  mat=np.array(self.eq).reshape((-1,self.size));u,s,vh=np.linalg.svd(mat,full_matrices=True)
  if any(1e-10<x<1e-7 for x in s):raise MotionNumericalGap('Constraint rank near numerical decision boundary')
  return vh[int(sum(s>1e-8)):].T
 def motion_in_null_space(self,row,sign,null):
  """Test one scaled direction before imposing unit motion on that direction."""
  projected=row@null
  norm=float(np.linalg.norm(projected))
  scale=max(float(np.linalg.norm(row)),1e-30)
  if norm<=1e-8*scale:return False
  if self.planar_patches:
   return self.motion(row,sign)['available']
  if self.ub:
   # Homogeneous one-sided restrictions can be tested in a bounded box
   # around zero within the equality null space. Never magnify a tiny
   # admissible component just to hit a prescribed unit displacement.
   objective=sign*projected/norm
   constraints=np.asarray(self.ub)@null
   result=linprog(-objective,A_ub=constraints,b_ub=np.zeros(len(constraints)),
                  bounds=[(-1.,1.)]*len(objective),method='highs',
                  options={'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
   if result.status!=0 or not np.all(np.isfinite(result.x)):
    raise MotionNumericalGap('Bounded reduced motion problem did not decide')
   # Any nonnegative multipliers give an independent upper bound on
   # the objective over the feasible box, even with redundant stops.
   multipliers=np.maximum(0.,-result.ineqlin.marginals)
   bound=float(np.linalg.norm(objective-constraints.T@multipliers,ord=1))
   if bound<=1e-8:return False
   witness=null@result.x
   error=max(float(np.max(np.abs(np.asarray(self.eq)@witness),initial=0.)) if self.eq else 0.,
             float(np.max(np.asarray(self.ub)@witness,initial=0.)))
   if error>1e-7 or float(objective@result.x)<=1e-8:
    raise MotionNumericalGap(f'Bounded movement remains uncertain: residual={error:.6g}, upper_bound={bound:.6g}')
   return True
  witness=null@(projected*(sign/norm**2))
  residual=max(float(np.max(np.abs(np.asarray(self.eq)@witness),initial=0.)),
               abs(float(row@witness)-sign)) if self.eq else abs(float(row@witness)-sign)
  if not np.isfinite(residual) or residual>1e-7:
   raise MotionNumericalGap(f'Null-space witness violates original constraints: residual={residual:.6g}, direction_projection={norm:.6g}')
  return True
 def motion(self,row,sign=1,extra=()):
  eq=np.array(self.eq+list(extra)+[row]).reshape((-1,self.size));rhs=np.zeros(len(eq));rhs[-1]=sign
  if self.planar_patches:
   from contact_linear_program import solve
   result=solve(np.zeros(self.size),eq,rhs,self.ub,self.planar_patches)
   # Every cut is a real boundary point and remains a necessary condition for
   # later queries. The analytic whole-patch oracle remains mandatory too.
   self.ub.extend(np.asarray(c['row']) for c in result.contact_cuts)
   if result.status==2:return dict(available=False,solver='full-planar-boundary-LP',contact_rounds=result.contact_rounds)
   er=float(np.max(abs(eq@result.x-rhs)));ur=float(max([0.]+list(np.asarray(self.ub).reshape(-1,self.size)@result.x)))
   return dict(available=True,solver='full-planar-boundary-LP',equality_residual=er,unilateral_residual=ur,
    complete_patch_violation=result.contact_maximum,contact_rounds=result.contact_rounds,
    body_twists={n:dict(translation=result.x[i:i+3].tolist(),rotation_per_mm=(result.x[i+3:i+6]/self.scale).tolist()) for n,i in self.idx.items()})
  ub=np.array(self.ub).reshape((-1,self.size)) if self.ub else None
  r=linprog(np.zeros(self.size),A_ub=ub,b_ub=np.zeros(len(self.ub)) if self.ub else None,A_eq=eq,b_eq=rhs,bounds=[(None,None)]*self.size,method='highs',options={'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
  def residuals(result):
   if result.status!=0 or result.x is None or not np.all(np.isfinite(result.x)):return float('inf'),float('inf')
   return float(np.max(np.abs(eq@result.x-rhs))),float(max([0.]+list(ub@result.x))) if self.ub else 0.
  method='highs'
  initial_residuals=residuals(r)
  if r.status not in (0,2) or (r.status==0 and max(initial_residuals)>1e-7):
   # Degenerate contact subsets can leave presolve undecided or produce an
   # inaccurate large witness despite success. Retry identical constraints
   # without presolve; require the original independent residual threshold.
   method='highs-ds-without-presolve'
   r=linprog(np.zeros(self.size),A_ub=ub,b_ub=np.zeros(len(self.ub)) if self.ub else None,A_eq=eq,b_eq=rhs,bounds=[(None,None)]*self.size,method='highs-ds',options={'presolve':False,'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
  if r.status==2:return dict(available=False,solver=method)
  if r.status!=0:raise MotionNumericalGap('Constraint solver did not decide: '+r.message)
  er,ur=residuals(r)
  if max(er,ur)>1e-7:raise MotionNumericalGap(f'Motion witness failed independent residual check: equality={er:.6g}, unilateral={ur:.6g}')
  return dict(available=True,solver=method,equality_residual=er,unilateral_residual=ur,
   body_twists={n:dict(translation=r.x[i:i+3].tolist(),rotation_per_mm=(r.x[i+3:i+6]/self.scale).tolist()) for n,i in self.idx.items()})
 def query(self,key,a,b,axis,point,allowed=(),require_spin=False):
  dirs=basis(axis);rows=[self.row(a,b,dirs[i%3],point,i>=3) for i in range(6)]
  escapes={}
  for i,d in enumerate(DOFS):
   if d in allowed:continue
   for sign in [-1,1]:
    witness=self.motion(rows[i],sign)
    if witness['available']:escapes[d+('+' if sign>0 else '-')]=witness
  spin={}
  if require_spin:
   for sign in [-1,1]:spin[str(sign)]=self.motion(rows[5],sign,rows[:5])
  return dict(id=key,a=a,b=b,verdict='NO' if escapes or any(not s['available'] for s in spin.values()) else 'YES',
   unwanted_motion_witnesses=escapes,intended_rotation=spin,allowed_free_dofs=list(allowed))
