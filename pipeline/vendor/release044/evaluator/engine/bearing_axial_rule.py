"""Measured sufficient failures of the published axial ring-isolation rule.

Use verified bearing-ring geometry, not occurrence names, declared stop labels,
or an assumed rotating owner. No friction, preload or extra restraint is added.
An empty violation list is NOT a complete bearing-support pass: curved/edge-only
contacts still require the existing contact analysis.
"""
import numpy as np
from brep_bounds import bounds

POLICY = 'bearing-axial-ring-isolation-v1'
EPS = 1e-5
AREA = 1e-6

def separate(a, b):
    x, y = bounds(a), bounds(b)
    return any(max(getattr(x,k+'Min')-getattr(y,k+'Max'),
                   getattr(y,k+'Min')-getattr(x,k+'Max')) > EPS for k in ('X','Y','Z'))

def evaluate(shapes, measured_bearings):
    contacts = []; violations = []
    for bearing in measured_bearings:
        axis = np.asarray(bearing['axis'],float)
        axis /= np.linalg.norm(axis)
        rings = [r['instance'] for r in bearing['rings']]
        end_faces = {}
        for ring in rings:
            end_faces[ring] = []
            for i, f in enumerate(shapes[ring].Faces,1):
                if type(f.Surface).__name__ != 'Plane': continue
                normal = np.asarray(list(f.normalAt(0,0)))
                if abs(abs(normal@axis)-1) <= 1e-7:
                    end_faces[ring].append((i,f,normal))
        for body in sorted(set(shapes)-set(rings)):
            by_ring = {}
            for ring in rings:
                if separate(shapes[body],shapes[ring]): continue
                patches = []
                for i,rf,rn in end_faces[ring]:
                    for j,bf in enumerate(shapes[body].Faces,1):
                        if type(bf.Surface).__name__ != 'Plane' or separate(rf,bf): continue
                        bn = np.asarray(list(bf.normalAt(0,0)))
                        if rn@bn > -1+1e-7: continue
                        patch = rf.common(bf)
                        if patch.Area <= AREA: continue
                        patches.append(dict(faces=[ring+':Face'+str(i),body+':Face'+str(j)],
                                            area_mm2=float(patch.Area),
                                            ring_outward_normal=rn.tolist()))
                if patches:
                    by_ring[ring] = patches
                    contacts.append(dict(bearing_id=bearing['bearing_id'],body=body,ring=ring,patches=patches))
            if all(ring in by_ring for ring in rings):
                violations.append(dict(bearing_id=bearing['bearing_id'],body=body,rings=rings,
                                       contacts=by_ring,reason='One rigid body makes axial material contact with both rings of the same bearing'))
    return dict(policy_id=POLICY,checked_bearings=[b['bearing_id'] for b in measured_bearings],
                violations=violations,measured_axial_contacts=contacts,
                scope='Positive-area opposed planar axial contact on verified annular rings; same rigid occurrence. No names or declared stop claims used.',
                limitation='No violation found is not an all-contact clearance certificate. Edge-only/curved contacts and multi-body rigid assemblies remain subject to independent support/contact analysis.',
                physical_lock_or_friction_claim=False)
