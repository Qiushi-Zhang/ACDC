"""Whole-product inventory and immutable native/STEP correspondence.

This records measured geometry only. The separate nominal purchased-mass metric
explicitly defines its aluminum CAD/cylinder approximation; no source fact or
physical FEM material is changed by inventory measurement.
"""
import math,json
from pathlib import Path
from outcomes import answer,unavailable

def evaluate(ctx,args):
    from cad import objects,volume_centroid,box,radial_upper
    from cad_copy import immutable_mesh
    from turned_dimensions import measure as turned
    from countersunk_dimensions import measure as countersunk
    from execution import write
    man=ctx['documents']['design_manifest.json'];names={r['instance_id'] for r in man['instances']}
    native=objects(ctx['source']/'assembly.FCStd');sh=ctx['shapes'];rows=[];differences=[]
    # Native documents may include separately declared external fixtures. They
    # are excluded from product metrics only after identity/material comparison.
    # Unknown solids are never hidden by container or label filtering.
    extras=set(native)-names
    if not names<=set(native) or not extras<=set(sh)-names:
        return unavailable('SUBMISSION_ERROR','inventory',dict(reason='Native/STEP occurrence inventory differs',native=sorted(native),step=sorted(names),unexpected=sorted(extras-set(sh))))
    from material_boolean import differences as compare
    comparisons=[]
    for n in sorted(extras):
        s,ns=sh[n],native[n]
        check=compare(s,ns,max(1e-4,s.Volume*2e-6),label='External occurrence '+n)
        comparisons.append(dict(instance=n,**check))
        if check['symmetric_difference_mm3']>max(1e-4,s.Volume*2e-6):
            return unavailable('SUBMISSION_ERROR','inventory',dict(reason='Native external occurrence differs from separately bound STEP',instance=n,comparison=check))
    out=ctx['output']/'cad';(out/'parts').mkdir(parents=True,exist_ok=True)
    for n in sorted(names):
        s=sh[n];ns=native[n]
        if any(len(q.Solids)!=1 or not q.isValid() or q.Volume<=0 for q in (s,ns)):
            return unavailable('SUBMISSION_ERROR','inventory',dict(reason='Each physical occurrence requires one valid positive-volume solid',instance=n))
        tensor=s.Solids[0].MatrixOfInertia
        # Volume/COM alone cannot distinguish different objects with the same
        # mass properties. Compare both material differences in world coordinates.
        check=compare(s,ns,max(1e-4,s.Volume*2e-6),label='Product occurrence '+n)
        comparisons.append(dict(instance=n,**check))
        dv=check['symmetric_difference_mm3']
        if dv>max(1e-4,s.Volume*2e-6):differences.append(dict(instance=n,**check))
        mesh=immutable_mesh(s,LinearDeflection=.02,AngularDeflection=.1,Relative=False)
        mesh.write(str(out/'parts'/(n+'.stl')))
        rows.append(dict(instance_id=n,volume_mm3=s.Volume,center_mm=list(volume_centroid(s)),
          bbox_mm=box(s),inertia_com_mm5=[[getattr(tensor,f'A{i}{j}') for j in (1,2,3)] for i in (1,2,3)],
          radial_bounds=radial_upper(s,[0,0]),turned_dimensions=turned(s),countersunk_dimensions=countersunk(s)))
    write(out/'inventory.json',dict(parts=rows));write(out/'correspondence.json',dict(differences=differences,comparisons=comparisons))
    if differences:return unavailable('SUBMISSION_ERROR','inventory',dict(reason='Native/STEP material differs',differences=differences))
    return answer('YES','inventory',dict(parts=rows,native_step_material_match=True,
       mesh_model='Linear deflection0.02mm/angular0.1rad; meshes used only for manufacturing'))

def dimensional_objectives(inventory):
    rows=inventory['parts']
    low=2*max([28.]+[p['radial_bounds']['radius_lower_mm'] for p in rows])
    high=2*max([28.]+[p['radial_bounds']['radius_upper_mm'] for p in rows])
    height=max([30.7]+[p['bbox_mm'][1][2] for p in rows])-min([0.]+[p['bbox_mm'][0][2] for p in rows])
    clamp=lambda x:max(0.,min(1.,x))
    # Explicitly bounded soft objective, independent of the exact hard-envelope
    # Boolean. Never describe a conservative bound as the measured diameter.
    return dict(diameter_interval_mm=[low,high],height_mm=height,
       diameter_points_interval=[4*clamp((70-high)/14),4*clamp((70-low)/14)],
       height_points=4*clamp((50-height)/19.3))
