"""Explicit original-facet reselection for a RIGID search surrogate.

The full original target boundary competes at the current pose. An old finite
patch may be replaced only by an outer caller, using the actual new facet's
normal and differentials. Existing patch/cone tolerances are unchanged. This
does not certify volume separation, a trajectory, forces or material strength.
"""
from dataclasses import dataclass
import time
import numpy as np
from .contact_features import FeatureSurface
from .finite_rigid import RigidPort
from .rigid_patch_contact import RigidVertexPatch
from .whole_surface import _point_triangle
from .volume_separation import digest


class RigidFacetMigrationRequired(ValueError):
    def __init__(self, report):
        super().__init__('Current original rigid target facet requires explicit outer reselection')
        self.report = report


@dataclass(frozen=True)
class SelectedRigidPatch:
    search: object
    contact: RigidVertexPatch
    selection: dict

    def final(self, q, deadline):
        selected, report = self.search.select(q, self.contact.source_vertex,
            identity=self.selection['identity'], deadline=deadline, preferred=self.contact)
        if selected is None or selected.contact is not self.contact:
            raise RigidFacetMigrationRequired(report)
        return self.contact.evaluate(q)


class RigidSurfaceSearch:
    def __init__(self, source, source_columns, source_center, target, target_columns,
                 target_center, *, tie_tolerance_mm=1e-10, max_facets=200000,
                 certify_nearest_ties=False):
        if type(source) is not FeatureSurface or type(target) is not FeatureSurface:
            raise ValueError('Complete volume-bound original surfaces required')
        if not np.isfinite(tie_tolerance_mm) or tie_tolerance_mm < 0 or not isinstance(max_facets, int) or max_facets < 1:
            raise ValueError('Explicit finite search bounds required')
        if len(target.faces) > max_facets or not len(target.faces):
            raise ValueError('Full target facet cap; no partial search')
        if type(certify_nearest_ties) is not bool:raise ValueError('Explicit certified tie-search option required')
        self.certify_nearest_ties=certify_nearest_ties
        self.source=source; self.target=target
        self.source_columns=np.asarray(source_columns, int).copy()
        self.target_columns=np.asarray(target_columns, int).copy()
        self.source_center=np.asarray(source_center, float).copy()
        self.target_center=np.asarray(target_center, float).copy()
        self.source_port=RigidPort.bind(self.source_columns,self.source_center,self.source_center)
        self.target_port=RigidPort.bind(self.target_columns,self.target_center,self.target_center)
        if np.intersect1d(self.source_columns,self.target_columns).size:
            raise ValueError('Distinct original rigid coordinates required')
        self.tie_tolerance_mm=float(tie_tolerance_mm)
        self.reference_hashes=(digest(source.positions),digest(source.faces),digest(target.positions),digest(target.faces))

    def check_contact(self, contact):
        if type(contact) is not RigidVertexPatch:
            raise ValueError('Original rigid vertex patch required')
        if contact.source_vertex not in self.source.node_faces or not 0 <= contact.target_face < len(self.target.faces):
            raise ValueError('Original surface feature identity mismatch')
        expected=[self.source.positions[contact.source_vertex],*self.target.positions[self.target.faces[contact.target_face]]]
        for i,(port,point) in enumerate(zip(contact.ports,expected)):
            cols=self.source_columns if i==0 else self.target_columns
            center=self.source_center if i==0 else self.target_center
            if not (np.array_equal(port.columns,cols) and np.array_equal(port.body_center,center) and np.array_equal(port.center,point)):
                raise ValueError('Original rigid body/feature binding mismatch')

    def select(self, q, vertex, *, identity, deadline, preferred=None):
        if time.monotonic() >= deadline: raise TimeoutError('Rigid facet search deadline')
        if not isinstance(vertex,(int,np.integer)) or vertex not in self.source.node_faces:
            raise ValueError('Original source boundary vertex required')
        if not isinstance(identity,str) or not identity: raise ValueError('Explicit original row identity required')
        if self.reference_hashes != (digest(self.source.positions),digest(self.source.faces),digest(self.target.positions),digest(self.target.faces)):
            raise ValueError('Original rigid search surface changed')
        if preferred is not None:
            self.check_contact(preferred)
            if preferred.source_vertex != vertex: raise ValueError('Original source vertex identity mismatch')
        a=self.source_port.state(q); b=self.target_port.state(q)
        point=a['rotation']@(self.source.positions[vertex]-self.source_center)+a['point']
        # Rigid pullback avoids allocating a transformed whole boundary. It
        # uses the CURRENT target pose and every ORIGINAL finite triangle.
        local=b['rotation'].T@(point-b['point'])+self.target_center
        triangles=self.target.positions[self.target.faces]
        distances=np.sqrt(_point_triangle(np.broadcast_to(local,(len(triangles),3)),triangles))
        if not np.isfinite(distances).all(): raise ValueError('Nonfinite complete target search')
        nearest=int(np.argmin(distances)); tied=np.flatnonzero(distances <= distances[nearest]+self.tie_tolerance_mm)
        report=dict(status='UNRESOLVED_CURRENT_RIGID_TARGET',identity=identity,source_vertex=int(vertex),
            target_facet_count=len(triangles),all_original_target_facets_searched=True,
            original_surface_hashes=list(self.reference_hashes),minimum_distance_mm=float(distances[nearest]),
            nearest_target_face=nearest,tied_target_faces=tied.tolist(),whole_volume_nonpenetration_certified=False,
            continuous_path_certified=False,material_equilibrium=False,physical_strength=None)
        contact=preferred
        if contact is None or not np.isin(tied,contact.patch['faces']).all():
            contact=RigidVertexPatch(self.source,int(vertex),self.source_columns,self.source_center,
                                     self.target,nearest,self.target_columns,self.target_center)
        if not np.isin(tied,contact.patch['faces']).all():
            # A strict rational distance certificate may disambiguate a
            # floating near-tie. Exact ties remain unresolved. All original
            # triangles compete, using unchanged rounded reference geometry;
            # this is not a relaxed tie, patch, normal or physical tolerance.
            if self.certify_nearest_ties:
                from .certified_rigid_nearest import relative_rigid_point,certify
                point=relative_rigid_point(self.source.positions[vertex],self.source_center,
                    np.asarray(q)[self.source_columns],self.target_center,np.asarray(q)[self.target_columns])
                proof=certify(point,self.target.positions,self.target.faces,nearest,deadline=deadline)
                report['strict_nearest_certificate']=proof
                resolved=proof['status']=='CERTIFIED_STRICT_ORIGINAL_TRIANGLE_NEAREST'
            else:resolved=False
            if not resolved:
                report['status']='UNRESOLVED_MULTIPLE_ORIGINAL_FINITE_PATCHES'
                return None,report
            # Preserve an existing original law if it already contains the
            # strictly nearest face. Otherwise keep the explicit new facet.
            if preferred is not None and nearest in preferred.patch['faces']:contact=preferred
            report['floating_tie_resolved_by_strict_certificate']=True
        try: row=contact.evaluate(q)
        except ValueError as e:
            report.update(status='UNRESOLVED_CURRENT_RIGID_GEOMETRY',reason=str(e));return None,report
        if time.monotonic() >= deadline: raise TimeoutError('Rigid facet search deadline')
        report.update(status='SELECTED_CURRENT_ORIGINAL_RIGID_PATCH',selected_target_face=contact.target_face,
            patch_faces=contact.patch['faces'].tolist(),gap_mm=float(row['values_mm'][0]),
            actual_normal=row['normal'].tolist(),source_normal_cone_verified=True,
            original_finite_patch_verified=True,preferred_row_retained=contact is preferred,
            patch_normal_tolerance=contact.patch['normal_tolerance'],patch_plane_tolerance_mm=contact.patch['plane_tolerance_mm'])
        return SelectedRigidPatch(self,contact,report.copy()),report
