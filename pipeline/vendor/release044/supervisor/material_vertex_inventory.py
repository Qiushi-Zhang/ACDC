"""Bounded current-material vertex/whole-target candidate inventory.

Every original boundary vertex is either compared with the whole current
target by the existing strict selector, or excluded by outward-expanded exact
coordinate AABBs of EVERY target triangle. This is a discrete candidate search,
not a pressure discretization, complete contact law, trajectory or force solve.
Edge/edge and nonsmooth feature modes remain explicitly unclassified.
"""
import time
import numpy as np
from .material_contact import MaterialBoundary
from .material_surface_search import MaterialSurfaceSearch
from .volume_separation import determinant_signs,digest


def inventory(source,target,state,*,identity_prefix,deadline,cutoff_mm=1e-9,
              max_vertices=200000,max_facets=200000,max_selected_vertices=20000,
              max_total_vertex_triangle_pairs=1000000000):
    if type(source) is not MaterialBoundary or type(target) is not MaterialBoundary:
        raise ValueError('Complete original material boundaries required')
    if not isinstance(identity_prefix,str) or not identity_prefix:
        raise ValueError('Explicit unique pair/direction identity prefix required')
    limits=(max_vertices,max_facets,max_selected_vertices,max_total_vertex_triangle_pairs)
    if any(type(v) is not int or v<1 for v in limits) or not np.isfinite(deadline):
        raise ValueError('Finite deadline and positive integer inventory caps required')
    if not np.isfinite(cutoff_mm) or cutoff_mm<0:raise ValueError('Finite nonnegative explicit search cutoff required')
    u=np.asarray(state,float)
    if u.ndim!=1 or not np.isfinite(u).all():raise ValueError('Finite complete material state required')
    def check():
        if time.monotonic()>=deadline:raise TimeoutError('Current material inventory deadline')
    check();search=MaterialSurfaceSearch(source,target,max_facets=max_facets)
    vertices=np.array(sorted(source.surface.node_faces),int);faces=target.surface.faces
    if not len(vertices) or len(vertices)>max_vertices or len(vertices)*len(faces)>max_total_vertex_triangle_pairs:
        raise ValueError('Complete current inventory exceeds declared cap')
    current=[]
    for body in (source,target):
        x=body.positions(u,np.arange(len(body.surface.positions)))
        if not np.isfinite(x).all():raise ValueError('Finite whole current body required')
        before=determinant_signs(body.surface.positions[body.tets],deadline)
        after=determinant_signs(x[body.tets],deadline)
        if not np.array_equal(before,after):raise ValueError('Inverted original material volume in candidate inventory')
        current.append(x)
    sx,tx=current;triangles=tx[faces]
    # min/max select original CURRENT binary coordinates exactly. Each single
    # subtraction/addition is rounded outward; inclusive comparisons cannot
    # discard a vertex within cutoff of any triangle. No sphere/tree heuristic.
    lower=np.nextafter(triangles.min(1)-cutoff_mm,-np.inf)
    upper=np.nextafter(triangles.max(1)+cutoff_mm,np.inf)
    if not np.isfinite(np.r_[lower.ravel(),upper.ravel()]).all():raise ValueError('Expanded bound overflow')
    candidates=[];aabb_candidate_pairs=0
    for start in range(0,len(vertices),128):
        check();ids=vertices[start:start+128];p=sx[ids]
        possible=np.all((p[:,None,:]>=lower[None])&(p[:,None,:]<=upper[None]),axis=2)
        aabb_candidate_pairs+=int(possible.sum());candidates.extend(ids[possible.any(1)].tolist())
        if len(candidates)>max_selected_vertices:raise ValueError('Current candidate vertex cap; no partial inventory')
    selections=[];contacts=[];rejected=[]
    for vertex in candidates:
        check();identity=identity_prefix+':vertex:'+str(vertex)
        selected,report=search.select(u,vertex,identity=identity,deadline=deadline)
        if selected is None:
            rejected.append(dict(vertex=vertex,id=identity,selection=report));continue
        row=selected.contact.evaluate(u)
        contacts.append(selected.contact)
        selections.append(dict(vertex=vertex,id=identity,target_face=selected.contact.face,
            gap_mm=float(row['gap_mm']),columns=row['columns'].tolist(),selection=report))
    check()
    report=dict(status='CURRENT_MATERIAL_VERTEX_SCOPE_INVENTORIED_NOT_COMPLETE_CONTACT_LAW',
        original_boundary_vertices=len(vertices),original_target_facets=len(faces),
        total_vertex_triangle_pairs=len(vertices)*len(faces),aabb_candidate_pairs=aabb_candidate_pairs,
        aabb_excluded_pairs=len(vertices)*len(faces)-aabb_candidate_pairs,
        candidate_vertices=candidates,whole_target_selections=len(candidates),
        wholly_aabb_excluded_vertices=len(vertices)-len(candidates),
        cutoff_mm=float(cutoff_mm),bounds_method='OUTWARD_SINGLE_OPERATION_EXPANDED_COORDINATE_AABB',
        source_current_coordinates_sha256=digest(sx),target_current_coordinates_sha256=digest(tx),
        reference_coordinates_sha256=[digest(b.surface.positions) for b in (source,target)],
        original_connectivity_sha256=[digest(b.tets) for b in (source,target)],
        original_faces_sha256=[digest(b.surface.faces) for b in (source,target)],
        source_boundary_vertices_sha256=digest(vertices),current_state_sha256=digest(u),
        selections=selections,rejected=rejected,selected_rows=len(contacts),
        all_original_material_volume_orientations_preserved=True,
        all_original_boundary_vertices_accounted_for=True,
        every_selected_vertex_searched_against_all_original_target_facets=True,
        source_cone_and_finite_face_tolerances_unchanged=True,
        edge_edge_modes_inventoried=False,nonsmooth_modes_resolved=False,
        complete_contact_manifold=False,pressure_discretization_validated=False,
        whole_body_separation_certified=False,material_equilibrium=False,
        physical_strength=None,accepted_initialization=False)
    return tuple(contacts),report
