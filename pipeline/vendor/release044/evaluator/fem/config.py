"""Local runtime binding. Source submissions and frozen releases are read-only."""
from pathlib import Path
ROOT = Path(__file__).resolve().parent
LEGACY = Path('/home/qiushi/Documents/Codex/2026-11-01/can-x20/hybrid_eval/releases/v1_3_28')
FROZEN = Path('/home/qiushi/Documents/Codex/2026-11-01/can-x20/mechascent_v2_claude_fable_5_2_medium_full_no_fem_three_20261123/evaluator')
RUNTIME = Path('/home/qiushi/Desktop/kimi test/.runtime/squashfs-root')
LIBS = Path('/home/qiushi/Documents/Codex/2026-11-02/alr/work/cadlibs')
PILOT = Path('/home/qiushi/Documents/Codex/2026-11-01/can-x20/mechascent_v2_claude_fable_5_2_medium_pilot_four_20261122/runs/20261123T003448Z-cbffb5be')
SAMPLES = {'D1': PILOT/'submissions/D1/f4513694a879',
           'D2': PILOT/'submissions/D2/208a4201e217',
           'D3': PILOT/'submissions/D3/930ffdf010a7'}
TORQUE_NMM = 119.375
MATERIALS = {
 'PLA': {'E':2000., 'nu':.35, 'tension':12., 'compression':20., 'shear':8.},
 'steel': {'E':200000., 'nu':.3, 'von_mises':200.},
 'aluminum': {'E':69000., 'nu':.33, 'von_mises':80.},
 'brass': {'E':100000., 'nu':.34, 'von_mises':80.}}

PROFILE = 'typed129-printed-seated-linear-uniform0p6'
STRESS_SCORING_POLICY = 'nominal-linear-stress-v1'
DEFAULT_MESH_SIZES = (0.6,)
