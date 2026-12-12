"""Release supplied material rows only after a complete volume-pair audit.

An old plane/edge normal is no longer an active contact law at a positive gap.
It remains an algebraic trial row, not fictitious verified contact geometry.
The sparse solver may release it only with EXACTLY zero force and independent
nonpenetration of every original material tetrahedron in both bodies. This is
discrete mesh evidence, not contact discovery, CAD engagement or a trajectory.
"""
import copy
import time
import numpy as np
from .material_contact import MaterialVertexFace
from .material_edge_contact import MaterialEdgePair
from .volume_separation import audit, determinant_signs, digest


class MaterialReleaseValidator:
    def __init__(self, contacts, *, gap_tolerance_mm=1e-9, max_pairs=2000000):
        if not np.isfinite(gap_tolerance_mm) or gap_tolerance_mm <= 0 or not isinstance(max_pairs, int) or max_pairs < 1:
            raise ValueError('Explicit bounded release contract required')
        self.contacts = tuple(contacts)
        if any(type(c) not in (MaterialVertexFace, MaterialEdgePair) for c in self.contacts):
            raise ValueError('Original independently bound material contact rows required')
        self.by_id = {c.id: c for c in self.contacts}
        if len(self.by_id) != len(self.contacts): raise ValueError('Unique original contact identities required')
        self.gap_tolerance_mm = float(gap_tolerance_mm); self.max_pairs = max_pairs
        self._cache = {}; self._reference = {}; self._orientations = {}

    def rows(self, u, *, final=False):
        from .sparse_unilateral import material_row
        result = []
        for contact in self.contacts:
            trial = material_row(contact, u, trial=True)
            if final and trial['values_mm'][0] <= self.gap_tolerance_mm:
                result.append(material_row(contact, u, trial=False))
            else:
                # No final geometry flag is set on inactive trial extensions.
                # Passing these to a solver WITHOUT this validator must fail.
                result.append(trial)
        return result

    def validate(self, u, row, normal_force_N, deadline, gap_tolerance_mm):
        if time.monotonic() >= deadline: raise TimeoutError('Material release deadline')
        if gap_tolerance_mm != self.gap_tolerance_mm or normal_force_N != 0.:
            raise ValueError('Release requires unchanged tolerance and exactly zero normal force')
        contact = self.by_id.get(row.get('id'))
        if contact is None or not np.array_equal(row['columns'], contact.columns):
            raise ValueError('Released row does not bind an original material contact')
        fresh = contact.evaluate(u, trial=True)
        if fresh['gap_mm'] <= self.gap_tolerance_mm or fresh['gap_mm'] != float(row['values_mm'][0]):
            raise ValueError('Current original row is not strictly open')
        if np.asarray(row['jacobian']).shape != (1, len(contact.columns)) or not np.allclose(
                row['jacobian'][0], fresh['gradient'], rtol=0, atol=1e-12):
            raise ValueError('Released differential does not match original material geometry')
        for e in np.eye(len(contact.columns)):
            if not np.allclose(row['hessian_product'](e, np.ones(1)), fresh['hessian']@e, rtol=0, atol=1e-11):
                raise ValueError('Released curvature does not match original material geometry')
        proof = self.pair_volume_proof(u, contact.source, contact.target, deadline)
        return dict(id=contact.id, gap_mm=fresh['gap_mm'], normal_force_N=0.,
                    released_with_complete_pair_volume_check=True,
                    old_cone_not_claimed_valid=True, volume_audit=proof)

    def pair_volume_proof(self, u, source, target, deadline):
        """Complete current original volumes, independent of an open gap.

        Hash-bound orientation and pair caches are numerical work reuse only.
        This can also validate closed-pair geometry during an explicit outer
        branch transition. It establishes neither forces nor a trajectory.
        """
        if time.monotonic() >= deadline: raise TimeoutError('Material volume deadline')
        if not any(source is c.source and target is c.target for c in self.contacts):
            raise ValueError('Original independently bound material pair required')
        positions = []; keys = []; refs = []
        for body in (source, target):
            x = body.positions(u, np.arange(len(body.surface.positions)))
            if not np.isfinite(x).all(): raise ValueError('Finite complete current material body required')
            reference_key = (body.offset, digest(body.surface.positions), digest(body.tets))
            if reference_key not in self._reference:
                self._reference[reference_key] = determinant_signs(body.surface.positions[body.tets], deadline)
            current_key = (reference_key, digest(x))
            if current_key not in self._orientations:
                if not np.array_equal(determinant_signs(x[body.tets], deadline), self._reference[reference_key]):
                    raise ValueError('Released body contains inverted material volume')
                if len(self._orientations) >= 256: self._orientations.clear()
                self._orientations[current_key] = True
            positions.append(x); refs.append(reference_key); keys.append(current_key)
        key = tuple(keys)
        if key not in self._cache:
            proof = audit(positions[0], source.tets, positions[1], target.tets,
                          deadline, max_pairs=self.max_pairs)
            if not proof['nonpenetration_certified']:
                raise ValueError('Released pair has positive mesh-volume overlap; old gap is insufficient')
            # Bound each reference body, original connectivity and current
            # coordinates; no stale state can reuse this proof.
            proof['reference_binding'] = refs
            if len(self._cache) >= 128: self._cache.clear()
            self._cache[key] = proof
        if time.monotonic() >= deadline: raise TimeoutError('Material volume deadline')
        return copy.deepcopy(self._cache[key])
