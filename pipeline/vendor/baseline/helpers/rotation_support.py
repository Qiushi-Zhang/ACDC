"""Frozen nominal revolute-support rank check; CAD and fit validity are external."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import numpy as np

METHOD = 'nominal-bearing-support-v1'
MOMENT_TYPES = {'double_row_angular_contact', 'four_point_contact', 'crossed_roller'}
TYPES = MOMENT_TYPES | {'radial', 'single_row_deep_groove', 'angular_contact', 'motor_internal'}

def analyze(spec):
    supports = spec.get('supports', [])
    if not supports:
        raise ValueError('At least one CAD-derived support is required')
    positions = []
    ids = set()
    for s in supports:
        if not s.get('bearing_id') or s['bearing_id'] in ids:
            raise ValueError('Unique bearing instance IDs required')
        ids.add(s['bearing_id'])
        if s.get('type') not in TYPES:
            raise ValueError('Unsupported nominal bearing type')
        z = s.get('z_mm')
        if isinstance(z, bool) or not isinstance(z, (int, float)) or not math.isfinite(z):
            raise ValueError('Finite local support plane position required')
        positions.append(z)
        if not isinstance(s.get('bilateral_axial_location'), bool):
            raise ValueError('Explicit bilateral axial location boolean required')
        if s['type'] == 'double_row_angular_contact':
            spacing = s.get('row_spacing_mm', 0)
            width = s.get('width_mm', 0)
            if not (isinstance(spacing, (int, float)) and isinstance(width, (int, float))
                    and math.isfinite(spacing) and math.isfinite(width) and 1e-5 < spacing < width):
                raise ValueError('Double row spacing must be positive and fit within bearing width')
    origin = positions[0]
    scale = max(1., max(abs(z-origin) for z in positions))
    rows = []
    planes = []
    for s in supports:
        z = s['z_mm']-origin
        # Numerically coincident planes cannot provide spurious tilt restraint.
        existing = next((v for v in planes if abs(z-v) <= 1e-5), None)
        if existing is not None:
            z = existing
        planes.append(z)
        z /= scale
        rows += [[1,0,0,0,z,0], [0,1,0,-z,0,0]]
        if s['bilateral_axial_location']:
            rows.append([0,0,1,0,0,0])
        if s['type'] in MOMENT_TYPES or s['type'] == 'motor_internal':
            rows += [[0,0,0,1,0,0], [0,0,0,0,1,0]]
    matrix = np.array(rows, dtype=float)
    sv = np.linalg.svd(matrix, compute_uv=False)
    rank = int(np.count_nonzero(sv > 1e-9))
    free_rotation = bool(np.max(np.abs(matrix[:,5])) <= 1e-9)
    return {'method': METHOD, 'joint_id': spec.get('joint_id'),
            'status': 'PASS' if rank == 5 and free_rotation else 'FAIL',
            'rank': rank, 'free_dof': 6-rank, 'intended_axis_rotation_free': free_rotation,
            'matrix': rows, 'singular_values': sv.tolist(), 'position_scale_mm': scale,
            'assumptions': 'Ideal bearing constraints only; verify CAD seats, ring attachment, type, coaxiality, retention and load paths separately.'}

def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['rank'])
    p.add_argument('spec')
    p.add_argument('output')
    a = p.parse_args()
    source = Path(a.spec)
    result = analyze(json.loads(source.read_text()))
    result['spec_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    Path(a.output).write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: result[k] for k in ('joint_id','status','rank','free_dof')}))

if __name__ == '__main__':
    main()
