"""Bind semantic gear declarations to the existing measured signed contact law.

Gear transfer is emitted once by the measured contact route, never as a bonded
joint. The inventory is checked even when legacy submissions omit declarations.
"""
import numpy as np

def contacts(data,sign):
    declared=[c for c in data['documents']['structural_interfaces']['connections'] if c['mechanism']=='gear_mesh']
    if 'gear_contacts' not in data:
        if declared:raise ValueError('Missing measured gear contact inventory')
        return []
    expected={}
    for i,s in enumerate(data['documents']['design_manifest']['stages'],1):
        for planet in s['planets']['instances']:
            for kind in ('sun','ring'):
                identity='gear_%s_%s_%s'%(i,kind,planet)
                if identity in expected:raise ValueError('Duplicate expected gear contact')
                expected[identity]=(s[kind]['instance'],planet)
    signed={}
    for direction in (1,-1):
        rows=data['gear_contacts'].get(str(direction),[])
        if len(rows)!=len(expected) or {g['id'] for g in rows}!=set(expected):
            raise ValueError('Measured signed gear contact inventory incomplete or duplicate')
        for g in rows:
            if (g['a'],g['b'])!=expected[g['id']] or [p['body'] for p in g['patches']]!=list(expected[g['id']]):
                raise ValueError('Measured gear contact body binding differs')
            normal=np.asarray(g['normal'],float);point=np.asarray(g['point_mm'],float)
            if normal.shape!=(3,) or point.shape!=(3,) or not np.isfinite(normal).all() or not np.isfinite(point).all() or abs(np.linalg.norm(normal)-1)>1e-8:
                raise ValueError('Invalid measured gear contact vector')
            if any(not p['faces'] for p in g['patches']):raise ValueError('Missing finite gear patch')
        signed[direction]=rows
    if sign not in signed:raise ValueError('Invalid gear load sign')
    return signed[sign]

def bindings(data,sign):
    rows=contacts(data,sign);bound={};used=set()
    for c in data['documents']['structural_interfaces']['connections']:
        if c['mechanism']!='gear_mesh':continue
        matches=[g for g in rows if {g['a'],g['b']}=={c['a'],c['b']}]
        if len(matches)!=1:raise ValueError('Gear declaration needs one unique measured contact: '+c['id'])
        g=matches[0]
        if c['id'] in bound or g['id'] in used:raise ValueError('Duplicate semantic gear transfer binding')
        bound[c['id']]=g;used.add(g['id'])
    return bound

def coverage(data,couplings,sign):
    rows=contacts(data,sign);bindings(data,sign)
    actual=[c for c in couplings if c['kind']=='finite_flank_pitch_normal']
    if len(actual)!=len(rows) or {c['id'] for c in actual}!={g['id'] for g in rows}:
        raise ValueError('FEM measured gear transfer inventory incomplete or duplicate')
    byid={c['id']:c for c in actual}
    for g in rows:
        c=byid[g['id']];expected=[g['normal']+[0,0,0]]
        if c['patches']!=g['patches'] or c['point_mm']!=g['point_mm'] or not np.array_equal(c['directions'],expected):
            raise ValueError('FEM gear transfer differs from measured signed contact: '+g['id'])
    return [g['id'] for g in rows]
