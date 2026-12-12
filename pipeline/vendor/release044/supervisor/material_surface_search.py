"""Current whole-material-surface facet selection and explicit migration.

All original target boundary triangles compete at the CURRENT material state;
no undeformed coplanar patch is kept planar/rigid. Only a unique strict face
interior and independently valid current material normal cone become a smooth
row. Seams, ties, vertices and edges stay explicit unsupported mode boundaries.
A frozen Newton row cannot silently switch columns, average normals, or extend
a facet. A changed selected facet requires a new bounded outer branch.
"""
from dataclasses import dataclass
import time
import numpy as np
from .material_contact import MaterialBoundary, MaterialVertexFace
from .whole_surface import _point_triangle, _plane_barycentric
from .volume_separation import determinant_signs, digest


class FacetMigrationRequired(ValueError):
    def __init__(self, report):
        super().__init__('Original finite material facet no longer selected; explicit outer branch required')
        self.report = report


@dataclass(frozen=True)
class SelectedMaterialFace:
    search: object
    contact: MaterialVertexFace
    selection: dict

    def final(self, u, deadline):
        candidate, report = self.search.select(u, self.contact.vertex,
                                              identity=self.contact.id, deadline=deadline)
        if candidate is None or candidate.contact.face != self.contact.face:
            raise FacetMigrationRequired(report)
        # Re-selection independently replays every original target facet and
        # current volume/cone gate, then preserves the frozen row's columns.
        return self.contact.evaluate(u)


class MaterialSurfaceSearch:
    def __init__(self, source, target, *, tie_tolerance_mm=1e-10, max_facets=200000):
        if type(source) is not MaterialBoundary or type(target) is not MaterialBoundary:
            raise ValueError('Complete original material boundaries required')
        if (max(source.offset,target.offset) < min(source.offset+source.surface.positions.size,
                                                   target.offset+target.surface.positions.size)):
            raise ValueError('Distinct original material coordinate ranges required')
        if not np.isfinite(tie_tolerance_mm) or tie_tolerance_mm < 0 or not isinstance(max_facets,int) or max_facets < 1:
            raise ValueError('Explicit finite search bounds required')
        if len(target.surface.faces) > max_facets: raise ValueError('Full target facet cap; no partial-surface selection')
        self.source=source;self.target=target;self.tie_tolerance_mm=float(tie_tolerance_mm)
        self._cache=None;self._reference_signs=None

    def _current(self, u, deadline):
        if time.monotonic() >= deadline: raise TimeoutError('Material facet search deadline')
        x=self.target.positions(u,np.arange(len(self.target.surface.positions)))
        if not np.isfinite(x).all():raise ValueError('Complete finite current target material state required')
        key=digest(x)
        if self._cache is None or key!=self._cache[0]:
            if self._reference_signs is None:
                self._reference_signs=determinant_signs(self.target.surface.positions[self.target.tets],deadline)
            if not np.array_equal(determinant_signs(x[self.target.tets],deadline),self._reference_signs):
                raise ValueError('Current target contains inverted original material volume')
            self._cache=(key,x[self.target.surface.faces].copy())
        return self._cache

    def select(self, u, vertex, *, identity, deadline):
        if not isinstance(vertex,(int,np.integer)) or vertex not in self.source.surface.node_faces:
            raise ValueError('Original material boundary source vertex required')
        if not isinstance(identity,str) or not identity:raise ValueError('Explicit branch identity required')
        key,triangles=self._current(u,deadline)
        point=self.source.positions(u,np.array([vertex]))[0]
        if not np.isfinite(point).all():raise ValueError('Finite current source vertex required')
        points=np.broadcast_to(point,(len(triangles),3))
        dist2=_point_triangle(points,triangles)
        if not np.isfinite(dist2).all():raise ValueError('Full target search produced a nonfinite distance')
        distance=np.sqrt(dist2);minimum=float(distance.min())
        tied=np.flatnonzero(distance<=minimum+self.tie_tolerance_mm)
        beta=_plane_barycentric(np.broadcast_to(point,(len(tied),3)),triangles[tied])
        report=dict(status='UNRESOLVED_NONSMOOTH_OR_TIED_TARGET',source_vertex=int(vertex),
                    target_facet_count=len(triangles),all_original_target_facets_searched=True,
                    target_current_coordinates_sha256=key,target_connectivity_sha256=digest(self.target.tets),
                    minimum_distance_mm=minimum,tied_target_faces=tied.tolist(),
                    projected_barycentric=beta.tolist(),unique_strict_face=False,
                    material_equilibrium=False,complete_contact_manifold=False,physical_strength=None)
        if len(tied)!=1 or beta[0].min()<=1e-10:
            if time.monotonic()>=deadline:raise TimeoutError('Material facet search deadline')
            return None,report
        face=int(tied[0])
        contact=MaterialVertexFace(self.source,int(vertex),self.target,face,identity=identity)
        try:row=contact.evaluate(u)
        except ValueError as e:
            report.update(status='UNRESOLVED_CURRENT_MATERIAL_GEOMETRY',reason=str(e));return None,report
        if time.monotonic()>=deadline:raise TimeoutError('Material facet search deadline')
        report.update(status='SELECTED_UNIQUE_CURRENT_MATERIAL_FACE',unique_strict_face=True,
                      selected_target_face=face,gap_mm=row['gap_mm'],minimum_adjacent_jacobian=row['minimum_adjacent_jacobian'],
                      source_normal_cone_verified=True,all_original_target_volume_orientations_preserved=True)
        return SelectedMaterialFace(self,contact,report.copy()),report
