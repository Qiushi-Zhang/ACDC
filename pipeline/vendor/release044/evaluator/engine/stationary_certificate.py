"""Sufficient immobility proof from already measured bilateral constraints.

Additional contacts can remove motions, but cannot create a motion excluded by
this subset. The converse is invalid: a nonzero residual is NOT a failure, and
this proof must never certify a rotating body's required free spin.
"""
import math

METHOD = 'measured-bilateral-stationary-subset-v1'
TOLERANCE = 1e-8


def certificate(net, stationary, ground):
    import numpy as np
    names = list(stationary)
    if not names or len(set(names)) != len(names) or ground not in net.idx:
        raise ValueError('Stationary certificate requires distinct bodies and a known ground')
    null = net.null()  # Retains the existing ambiguous-rank rejection.
    queries = []
    for name in names:
        rows = [net.row(name, ground, np.eye(3)[i % 3], net.centers[name], i >= 3)
                for i in range(6)]
        residuals = [float(np.linalg.norm(row @ null)) for row in rows]
        if not all(math.isfinite(x) for x in residuals):
            raise ArithmeticError('Non-finite stationary certificate')
        queries.append(dict(a=name, reference=ground, residuals=residuals,
                            verdict='YES' if max(residuals) <= TOLERANCE else None))
    return dict(method=METHOD, status='SUFFICIENT' if all(q['verdict'] == 'YES' for q in queries) else 'INCONCLUSIVE',
                tolerance=TOLERANCE, queries=queries, ground=ground,
                matrix=dict(bodies=net.names, centers_mm={k:v.tolist() for k,v in net.centers.items()},
                            length_scale_mm=net.scale, equalities=[x.tolist() for x in net.eq],
                            equality_labels=net.labels.copy(), nullity=null.shape[1]),
                limitation='Sufficient nominal stationary restraint only; no free-spin, complete-contact, load-capacity or preload certificate.')


def optional_certificate(net, stationary, ground):
    # This sufficient-only shortcut must not break a previously working full
    # contact query merely because its earlier subset has ambiguous rank.
    # Numerical uncertainty denies shortcut credit; coding faults still raise.
    if not stationary:
        return dict(method=METHOD, status='INCONCLUSIVE', reason='No stationary population; retain original query semantics')
    try:
        return certificate(net, stationary, ground)
    except ArithmeticError as exc:
        return dict(method=METHOD, status='INCONCLUSIVE', reason=str(exc))


def sufficient(proof, expected, ground):
    """Check the internal worker certificate's coverage and finite residuals."""
    if not isinstance(proof, dict) or proof.get('method') != METHOD or proof.get('status') != 'SUFFICIENT':
        return False
    queries = proof.get('queries', [])
    if not expected or len(queries) != len(expected) or {q.get('a') for q in queries} != set(expected):
        return False
    if proof.get('ground') != ground or proof.get('tolerance') != TOLERANCE:
        return False
    for q in queries:
        r = q.get('residuals', [])
        if q.get('reference') != ground or q.get('verdict') != 'YES' or len(r) != 6:
            return False
        if any(not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 or x > TOLERANCE for x in r):
            return False
    return True
