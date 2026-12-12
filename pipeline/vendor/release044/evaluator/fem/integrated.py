"""Offline numerical child; accepts an internal current-worker packet on stdin.

This is not a public certificate-admission API. The engine creates the packet
from its in-memory results; all published scores come through that engine.
"""
import json,sys,math,time,subprocess
from pathlib import Path
import numpy as np
from config import ROOT,PROFILE,DEFAULT_MESH_SIZES
from evaluate import command,dump,sha,aggregate
from criteria import decide

class NumericalValidationFailure(ValueError):
 """An explicit original numerical/coverage gate, not an implementation fault."""

def verify(packet):
 source=Path(packet['source']).resolve();root=ROOT.parent
 if packet['schema']!='worker-fem-admission-v1' or packet['nominal_mesh_size_mm']!=.6 or packet['scope']!='benchmark':raise ValueError('Wrong FEM packet/profile')
 for directory,hashes in ((source,packet['input_hashes']),(root,packet['code_binding'])):
  for name,digest in hashes.items():
   p=(directory/name).resolve()
   if not p.is_relative_to(directory) or not p.is_file() or sha(p)!=digest:raise ValueError('Input/code hash changed: '+name)
 from runtime_identity import verify_runtime
 verify_runtime(ROOT/'runtime_binding.json')
 return source

def validate_case(case,expected,sign,out):
 if case['profile']!=PROFILE or case['input_torque_Nm']!=sign*.119375:raise ValueError('Wrong load/profile')
 rows=case['parts']
 if len(rows)!=len(expected) or {p['part'] for p in rows}!=set(expected):raise NumericalValidationFailure('Incomplete stress inventory')
 for key in ('interface_relative_residual','rigid_equilibrium_relative_residual','energy_relative_error','force_relative_error','moment_relative_error'):
  v=case['checks'][key]
  if not math.isfinite(v) or not 0<=v<1e-5:raise NumericalValidationFailure('Failed numerical check '+key)
 for row in rows:
  if not 0<=row['equilibrium_relative_residual']<1e-5 or not 0<=row['mesh_volume_relative_error']<=.04:raise NumericalValidationFailure('Invalid part numerical check: '+row['part'])
  if not 0<row['nodes']<=360000 or not 0<row['elements']<=1800000:raise NumericalValidationFailure('Mesh resource limit: '+row['part'])
  if not (out/(row['part']+'_field.npz')).is_file():raise NumericalValidationFailure('Missing full field: '+row['part'])
  with np.load(out/(row['part']+'_field.npz'),allow_pickle=False) as data:
   needed={'xyz','tets','displacement_mm','stress_MPa','principal_MPa','von_mises_MPa','utilization','reaction_N','applied_N'}
   if set(data.files)!=needed or any(not np.isfinite(data[k]).all() for k in needed):raise NumericalValidationFailure('Missing/nonfinite full field: '+row['part'])
   if data['xyz'].shape!=(row['nodes'],3) or data['tets'].shape!=(row['elements'],4):raise NumericalValidationFailure('Field mesh coverage mismatch: '+row['part'])
   for name,key in (('von_mises_MPa','max_von_mises_MPa'),('utilization','max_utilization')):
    if data[name].shape!=(row['elements'],) or not math.isclose(float(data[name].max()),row[key],rel_tol=1e-10,abs_tol=1e-12):raise ValueError('Field summary differs')
 if not case['gear_normal_forces'] or any(not math.isfinite(g['normal_force_N']) or g['normal_force_N'] < -1e-7 for g in case['gear_normal_forces']):raise NumericalValidationFailure('Inconsistent gear contact force')
 rotation=max([case['checks']['max_motor_rotation_rad']]+[p['body_rotation_rad'] for p in rows])
 fraction=max(p['elastic_displacement_span_fraction'] for p in rows);util=max(p['max_utilization'] for p in rows)
 if any(not math.isfinite(v) or v<0 for v in (rotation,fraction,util)):raise ValueError('Invalid strength/regime quantity')
 decision=decide(True,util,rotation,fraction,case['input_torque_Nm'])
 if not case['numerical_valid']:raise NumericalValidationFailure('Solver did not satisfy all numerical validity checks')
 if case['strength_decision']!=decision or case['status']!=decision['status']:raise ValueError('Inconsistent strength/regime decision')

def run(packet,out):
 started=time.monotonic();source=verify(packet)
 dump(out/'admission.json',packet)
 command('extract.py',[source,out/'cad',out/'admission.json'],out,cad=True)
 command('shoulders.py',[source,out/'cad'],out,cad=True)
 if packet.get('model_proposals') is not None:dump(out/'cad/model_proposals.json',packet['model_proposals'])
 from rigid_screen import run as rigid_screen
 readiness=rigid_screen(out/'cad')
 dump(out.parent/'fem_readiness.json',dict(stage='EARLY_SUBMISSION_FEM_READINESS',
  status='READY_TO_ATTEMPT_FEM' if readiness['status']=='READY' else 'NOT_READY',
  boundary_condition_screen=readiness,numerical_convergence_guaranteed=False,
  mesh_executed=False,solve_executed=False,input_hashes=packet['input_hashes'],code_binding=packet['code_binding']))
 if readiness['status']!='READY':
  dump(out/'result.json',dict(status='UNRESOLVED_RIGID_MODES',nominal_discrete_verdict=None,
   nominal_discrete_score=None,physical_strength_verdict=None,reason='The applied motor load is incompatible with unrestrained modes of the original FEM contact/anchor topology; no stress solution is accepted.',
   readiness=readiness,nominal_mesh_size_mm=.6,mesh_executed=False,solve_executed=False,
   input_hashes=packet['input_hashes'],code_binding=packet['code_binding'],source_unchanged=True,elapsed_seconds=time.monotonic()-started))
  verify(packet)
  return
 data=json.loads((out/'cad/extraction.json').read_text());expected=set(data['parts'])-__import__('body_scope').rigid_bodies(data)
 md=out/'mesh_0.6';command('mesh.py',[out/'cad',md,.6],out)
 measured=json.loads((md/'meshing.json').read_text())
 if measured['nominal_h_mm']!=.6 or len(measured['parts'])!=len(expected) or {p['part'] for p in measured['parts']}!=expected:raise ValueError('Incomplete uniform mesh coverage')
 for n in expected:
  s=json.loads((md/n/'settings.json').read_text())
  if s['nominal_h_mm']!=.6 or s['local_h_mm']!=.6 or s['min_circle_nodes']!=48:raise ValueError('Mesh policy differs')
 cases=[]
 for sign in (1,-1):
  dest=out/('solve_0.6_'+str(sign));command('assemble.py',[out/'cad',md,dest,sign],out)
  c=json.loads((dest/'result.json').read_text());validate_case(c,expected,sign,dest);cases.append(c)
 verify(packet)
 result=aggregate([(.6,cases)])
 result.update(input_hashes=packet['input_hashes'],code_binding=packet['code_binding'],source_unchanged=True,
  stress_coverage=dict(expected=sorted(expected),checked_per_sign=[sorted(p['part'] for p in c['parts']) for c in cases]),
  scope_note='Full-format inputs; same-process verified mechanical prerequisites. Typed129 stress coverage is printed bodies only; purchased/supplied rigid intermediaries transmit loads without stress fields. Logical inserts and external ideal fixtures have no stress field.',
  cases=[dict(sign=sign,status=c['status'],strength_decision=c['strength_decision'],checks=c['checks']) for sign,c in zip((1,-1),cases)],elapsed_seconds=time.monotonic()-started)
 dump(out/'result.json',result)

def main(packet,out):
 try:run(packet,out)
 except (NumericalValidationFailure, subprocess.TimeoutExpired) as e:
  verify(packet)
  dump(out/'result.json',dict(status='FEM_UNEVALUABLE',nominal_discrete_verdict=None,
   nominal_discrete_score=None,physical_strength_verdict=None,
   reason_code='TIME_LIMIT_EXCEEDED' if isinstance(e,subprocess.TimeoutExpired) else 'NUMERICAL_VALIDATION_FAILED',
   reason=str(e),error=type(e).__name__,input_hashes=packet['input_hashes'],code_binding=packet['code_binding'],source_unchanged=True))

if __name__=='__main__':
 out=Path(sys.argv[1]).resolve()
 try:main(json.load(sys.stdin),out)
 except Exception as e:
  dump(out/'error.json',dict(status='EVALUATOR_ERROR',score=None,physical_verdict=None,error=type(e).__name__,reason=str(e)));raise
