"""Bounded whole-tetrahedral-volume nonpenetration at one supplied state.

Every original tetrahedron is retained, including interior elements. Exact
coordinate min/max comparisons cover the broad phase. The narrow phase uses
outward IEEE-754 projection intervals; ambiguous cases fall back to exact
rational separating axes. No positive overlap is discarded by a tolerance.
Containment is covered. This certifies the supplied rounded mesh only, never
CAD, an intervening trajectory, element quality, equilibrium or strength.
"""
from fractions import Fraction
from itertools import combinations
import hashlib
import time
import numpy as np
from .exact_tet_overlap import certificate, verify, _sub, _cross, _dot

EDGES = tuple(combinations(range(4), 2))
FACES = tuple(combinations(range(4), 3))


def determinant_signs(v, deadline):
    """Checked signs for every supplied tet, with exact ambiguous fallback."""
    def mul(a, b):
        q = np.stack([a[i]*b[j] for i in (0, 1) for j in (0, 1)])
        return np.nextafter(q.min(0), -np.inf), np.nextafter(q.max(0), np.inf)
    d = v[:, 1:]-v[:, :1]
    interval = np.nextafter(d, -np.inf), np.nextafter(d, np.inf)
    lo = np.zeros(len(v)); hi = lo.copy()
    for perm, sign in (((0, 1, 2), 1), ((1, 2, 0), 1), ((2, 0, 1), 1),
                       ((2, 1, 0), -1), ((1, 0, 2), -1), ((0, 2, 1), -1)):
        terms = [(interval[0][:, i, j], interval[1][:, i, j]) for i, j in enumerate(perm)]
        a, b = mul(mul(terms[0], terms[1]), terms[2])
        if sign < 0: a, b = -b, -a
        lo = np.nextafter(lo+a, -np.inf); hi = np.nextafter(hi+b, np.inf)
    if not np.isfinite(np.r_[lo, hi]).all(): raise ValueError('Volume interval overflow')
    signs = np.where(lo > 0, 1, np.where(hi < 0, -1, 0))
    for i in np.flatnonzero(signs == 0):
        if time.monotonic() >= deadline: raise TimeoutError('Exact material volume deadline')
        p = [[Fraction.from_float(float(x)) for x in row] for row in v[i]]
        value = _dot(_sub(p[1], p[0]), _cross(_sub(p[2], p[0]), _sub(p[3], p[0])))
        if not value: raise ValueError('Exact degenerate tetrahedron')
        signs[i] = 1 if value > 0 else -1
    return signs


def digest(array):
    a = np.ascontiguousarray(array)
    return hashlib.sha256(str((a.shape, a.dtype.str)).encode() + a.tobytes()).hexdigest()


def _axes(a, b):
    edges = [[v[j]-v[i] for i, j in EDGES] for v in (a, b)]
    return np.array([np.cross(v[j]-v[i], v[k]-v[i]) for v in (a, b) for i, j, k in FACES]
                    + [np.cross(u, v) for u in edges[0] for v in edges[1]])


def _projection_bounds(v, axes):
    # The axes themselves may be rounded: ANY nonzero separating direction is
    # sufficient. Each multiply/add is enclosed individually, without BLAS or
    # assumptions about cancellation, axis normalization or a geometry epsilon.
    terms = v[None, :, :] * axes[:, None, :]
    low = np.nextafter(terms, -np.inf)
    high = np.nextafter(terms, np.inf)
    for j in (1, 2):
        low[:, :, 0] = np.nextafter(low[:, :, 0] + low[:, :, j], -np.inf)
        high[:, :, 0] = np.nextafter(high[:, :, 0] + high[:, :, j], np.inf)
    if not np.isfinite(np.r_[low.ravel(), high.ravel()]).all():
        raise ValueError('Projection interval overflow; no certificate')
    return low[:, :, 0].min(axis=1), high[:, :, 0].max(axis=1)


def separating_axis(a, b, deadline):
    """A checked separating plane, or an exact positive-volume witness."""
    if time.monotonic() >= deadline: raise TimeoutError('Volume separation deadline')
    axes = _axes(a, b)
    valid = np.any(axes != 0, axis=1) & np.isfinite(axes).all(axis=1)
    axes = axes[valid]
    if len(axes):
        al, ah = _projection_bounds(a, axes); bl, bh = _projection_bounds(b, axes)
        ids = np.flatnonzero((ah <= bl) | (bh <= al))
        if len(ids):
            i = int(ids[0])
            return dict(separated=True, method='OUTWARD_PROJECTION_INTERVAL', axis=axes[i].tolist(),
                        intervals=[[float(al[i]), float(ah[i])], [float(bl[i]), float(bh[i])]])
    rational = [[[Fraction.from_float(float(x)) for x in p] for p in v] for v in (a, b)]
    ea, eb = [[_sub(v[j], v[i]) for i, j in EDGES] for v in rational]
    exact_axes = [_cross(_sub(v[j], v[i]), _sub(v[k], v[i])) for v in rational for i, j, k in FACES]
    exact_axes += [_cross(u, v) for u in ea for v in eb]
    for axis in exact_axes:
        if time.monotonic() >= deadline: raise TimeoutError('Exact separating-axis deadline')
        if not any(axis): continue
        pa, pb = [[_dot(p, axis) for p in v] for v in rational]
        if max(pa) <= min(pb) or max(pb) <= min(pa):
            return dict(separated=True, method='EXACT_RATIONAL_AXIS', axis_exact=list(map(str, axis)),
                        intervals_exact=[[str(min(p)), str(max(p))] for p in (pa, pb)])
    witness = certificate(a, b, deadline)
    result = verify(a, b, witness)
    if result['status'] != 'EXACT_ROUNDED_TET_OVERLAP':
        raise ArithmeticError('Exact SAT and independent primal/dual witness disagree')
    return dict(separated=False, method='EXACT_POSITIVE_VOLUME', overlap=witness)


def audit(xa, ta, xb, tb, deadline, *, max_pairs=2000000):
    """Exhaustive, bounded, discrete volume-pair audit; stops at first overlap."""
    if not isinstance(max_pairs, int) or max_pairs < 1 or not np.isfinite(deadline):
        raise ValueError('Explicit finite deadline and positive pair cap required')
    arrays = []
    for x, t in ((xa, ta), (xb, tb)):
        x = np.asarray(x, dtype=float); t = np.asarray(t)
        if (x.ndim != 2 or x.shape[1] != 3 or not len(x) or not np.isfinite(x).all() or
            t.ndim != 2 or t.shape[1] != 4 or not len(t) or t.dtype.kind not in 'iu' or
            t.min() < 0 or t.max() >= len(x) or np.any(np.diff(np.sort(t, axis=1), axis=1) == 0)):
            raise ValueError('All original finite tetrahedra required')
        arrays.append((x, t))
    (xa, ta), (xb, tb) = arrays
    a, b = xa[ta], xb[tb]
    determinant_signs(a, deadline); determinant_signs(b, deadline)
    lo_a, hi_a, lo_b, hi_b = a.min(1), a.max(1), b.min(1), b.max(1)
    order = np.argsort(lo_b[:, 0], kind='stable'); sorted_low = lo_b[order, 0]
    counts = dict(aabb_candidates=0, interval_separated=0, exact_axis_separated=0)
    common = dict(coordinate_hashes=[digest(xa), digest(xb)], connectivity_hashes=[digest(ta), digest(tb)],
                  tetrahedra=[len(ta), len(tb)], total_pairs=len(ta)*len(tb),
                  supplied_rounded_mesh_only=True, CAD_nonpenetration_certified=False,
                  continuous_path_certified=False, physical_strength=None)
    for i in range(len(a)):
        if time.monotonic() >= deadline: raise TimeoutError('Whole-volume broad-phase deadline')
        # Inclusive bounds retain touching candidates. Search uses comparisons
        # of original coordinate extrema, never approximate centers/radii.
        stop = np.searchsorted(sorted_low, hi_a[i, 0], side='right')
        candidates = order[:stop]
        keep = np.all(hi_b[candidates] >= lo_a[i], axis=1) & np.all(lo_b[candidates] <= hi_a[i], axis=1)
        for j in candidates[keep]:
            counts['aabb_candidates'] += 1
            if counts['aabb_candidates'] > max_pairs: raise ValueError('Whole-volume candidate cap; no separation certificate')
            r = separating_axis(a[i], b[j], deadline)
            if not r['separated']:
                return dict(common, **counts, status='POSITIVE_MESH_VOLUME_OVERLAP',
                            complete_pair_coverage=False, nonpenetration_certified=False,
                            first_overlap=dict(tetrahedra=[int(i), int(j)], **r))
            counts['interval_separated' if r['method'] == 'OUTWARD_PROJECTION_INTERVAL' else 'exact_axis_separated'] += 1
    return dict(common, **counts, status='WHOLE_MESH_VOLUMES_NONOVERLAPPING',
                aabb_separated_pairs=common['total_pairs']-counts['aabb_candidates'],
                complete_pair_coverage=True, nonpenetration_certified=True)
