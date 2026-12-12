"""Distinct final geometry requirements for supported material contact families."""
def valid_material_geometry(row):
    if row.get('algebraic_trial_only',False) or row.get('adjacent_volume_verified') is not True or row.get('source_cone_verified') is not True:return False
    family=row.get('contact_geometry_kind','material_vertex_face')
    if family=='material_vertex_face':return row.get('finite_face_verified') is True
    if family=='material_skew_edge':return row.get('finite_edges_verified') is True and row.get('target_cone_verified') is True
    return False
