"""Same-body contact with both verified bearing rings: prospective policy NO.

Uses whole CAD boundary distance, including area/edge/point contacts, without
inventing mechanical locks. A rule-only pass is never a support pass.
"""
import math
import Part
from bearing_axial_rule import separate, EPS

POLICY = 'bearing-ring-isolation-v2'

def evaluate(shapes, measured_bearings):
    contacts = []; violations = []; per_bearing = []
    for bearing in measured_bearings:
        rings = [r['instance'] for r in bearing['rings']]
        if len(rings) != 2 or len(set(rings)) != 2:
            raise ValueError('Expected two independently verified bearing rings')
        offenders = []
        for body in sorted(set(shapes) - set(rings)):
            by_ring = {}
            for ring in rings:
                if separate(shapes[body], shapes[ring]):
                    continue
                distance, points, _ = shapes[body].distToShape(shapes[ring])
                distance = float(distance)
                if not math.isfinite(distance) or distance < 0:
                    raise ArithmeticError('Invalid CAD contact distance')
                if distance > EPS:
                    continue
                if not points:
                    raise ArithmeticError('Contact distance lacks a geometric witness')
                witnesses = []; rejected_witnesses = 0
                for a, b in points:
                    coordinates = [float(x) for p in (a, b) for x in p]
                    if not all(math.isfinite(x) for x in coordinates):
                        raise ArithmeticError('Nonfinite CAD contact witness')
                    # Some CAD-kernel results include additional placeholder
                    # endpoints. Retain only pairs independently on both
                    # boundaries and consistent with the reported distance.
                    residuals = [float(Part.Vertex(a).distToShape(shapes[body])[0]),
                                 float(Part.Vertex(b).distToShape(shapes[ring])[0]),
                                 abs(float((a-b).Length)-distance)]
                    if not all(math.isfinite(x) and 0 <= x <= EPS for x in residuals):
                        rejected_witnesses += 1
                        continue
                    witnesses.append(dict(body_point_mm=coordinates[:3], ring_point_mm=coordinates[3:]))
                if not witnesses:
                    raise ArithmeticError('Contact distance lacks an independently consistent boundary witness')
                measured = dict(bearing_id=bearing['bearing_id'], body=body, ring=ring,
                                distance_mm=distance, witness_points=witnesses,
                                rejected_kernel_witness_count=rejected_witnesses)
                by_ring[ring] = measured
                contacts.append(measured)
            if len(by_ring) == 2:
                offenders.append(body)
                violations.append(dict(bearing_id=bearing['bearing_id'], body=body,
                    rings=rings, contacts=by_ring,
                    reason='The same body contacts both rings of this bearing under the published nominal contact tolerance'))
        per_bearing.append(dict(bearing_id=bearing['bearing_id'],
            rule_verdict='NO' if offenders else 'YES',
            bearing_support_verdict='NO' if offenders else None,
            offending_bodies=offenders,
            decision_basis='BENCHMARK_POLICY' if offenders else 'THIS_RULE_ONLY',
            reason='Both-ring contact is prohibited' if offenders else 'No same-body two-ring contact found; all other support checks remain required'))
    return dict(policy_id=POLICY, contact_tolerance_mm=EPS,
        checked_bearings=[b['bearing_id'] for b in measured_bearings],
        violations=violations, measured_contacts=contacts, per_bearing_results=per_bearing,
        physical_lock_or_friction_claim=False,
        scope='Same product body; all CAD contact feature types; independently verified ring geometry',
        limitation='Rule-only YES is not bearing-support YES. Multi-body groups and unverified rings are not certified by this detector; existing independent checks still apply.')
