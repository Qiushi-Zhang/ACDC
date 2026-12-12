"""CAD-authoritative origin for explicitly bound, independently measured seats.

This does not locate a new feature, change CAD, or relax a physical tolerance.
The caller must first verify the original opposed cylindrical pair, engagement,
diametral fit and full-circle/aggregate surface coverage. Direction remains a
checked declaration; the point on the axis comes from those exact CAD faces.
"""
import copy
import numpy as np

POLICY = 'measured-seat-origin-v1'


def reconcile(connection, refs, measurement, eps):
    owners = [ref.rsplit(':Face', 1)[0] for ref in refs]
    if len(owners) != 2 or len(set(owners)) != 2 or set(owners) != {connection['a'], connection['b']}:
        raise ValueError('Seat face identities must bind both original connection endpoints')
    if connection['mechanism'] != 'interference_fit' or refs not in connection['mating_faces']:
        raise ValueError('Measured seat must be an explicit original interference-fit face pair')
    if measurement['kind'] != 'coaxial_seat':
        raise ValueError('Measured coaxial seat required')
    declared = np.asarray(connection['frame']['origin_mm'], float)
    axis = np.asarray(connection['frame']['axis'], float)
    point = np.asarray(measurement['axis_point_mm'], float)
    measured_axis = np.asarray(measurement['axis'], float)
    if any(v.shape != (3,) or not np.all(np.isfinite(v)) for v in (declared, axis, point, measured_axis)) or np.linalg.norm(axis) == 0:
        raise ValueError('Invalid seat frame')
    axis = axis / np.linalg.norm(axis)
    if np.linalg.norm(np.cross(axis, measured_axis)) > 1e-7:
        raise ValueError('Declared seat direction differs from measured cylinder')
    offset = float(np.linalg.norm(np.cross(declared-point, axis)))
    if offset <= eps:
        return None
    return dict(policy=POLICY, connection=connection['id'], faces=list(refs),
                declared_frame=copy.deepcopy(connection['frame']),
                measured_axis=measured_axis.tolist(), measured_origin_mm=point.tolist(),
                declared_axis_offset_mm=offset, prior_metadata_tolerance_mm=eps,
                authority='Explicit original mating-face identities and independently measured coaxial seat',
                geometry_changed=False, granted_additional_constraints=False,
                qualification='Origin metadata discrepancy only; no claim about its cause or manufacturing accuracy')
