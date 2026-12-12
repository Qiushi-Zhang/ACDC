"""Exact full-annular conical seating under independent axial restraint.

For a nondegenerate cone r(z)=r0+m*z, relative normal velocity is
tx*cos(theta)+ty*sin(theta)-m*tz
 +(z+m*r(z))*(wy*cos(theta)-wx*sin(theta)).
Independent tz=0 and nonpenetration over a full circle imply both Fourier
coefficients vanish. Two distinct z stations force tx=ty=wx=wy=0 because
d(z+m*r(z))/dz=1+m*m>0. Axial spin remains free. This is geometric contact,
not friction, preload, strength, or a new installed-clamp rigidity assumption.
"""
import math
import numpy as np
from bearing_nominal_cad import interval,patch_pair


class ConicalGap(ValueError):pass


def measure(af,bf):
    if any(type(f.Surface).__name__!='Cone' for f in (af,bf)):
        raise ConicalGap('Conical contact requires two measured cone faces')
    ax=np.array(list(af.Surface.Axis),float);ax/=np.linalg.norm(ax)
    origin=np.array(list(af.Surface.Center),float)
    other=np.array(list(bf.Surface.Axis),float)
    if np.linalg.norm(np.cross(ax,other))>1e-7 or np.linalg.norm(np.cross(np.array(list(bf.Surface.Center))-origin,ax))>1e-7:
        raise ConicalGap('Conical faces are not coaxial')
    try:patch=patch_pair(af,bf)
    except ValueError as e:raise ConicalGap(str(e))
    common=af.common(bf)
    if len(common.Faces)!=1 or type(common.Faces[0].Surface).__name__!='Cone':
        raise ConicalGap('A single measured conical contact patch is required')
    try:return _full_annulus(common,patch,ax,origin)
    except ConicalGap as exc:
        if str(exc)!='Contact is not the complete positive-area conical annulus':raise
        return _annular_subset(common,patch,ax,origin)


def _full_annulus(common,patch,ax,origin):
    rows=[]
    # A complete annular subpatch suffices; neither parent face must end at
    # the contact boundaries. Circumferentially partial contact still fails.
    for f in common.Faces:
        lo,hi=interval(f,ax.tolist());circles=[]
        for e in f.Edges:
            c=e.Curve
            if type(c).__name__!='Circle':continue
            if np.linalg.norm(np.cross(np.array(list(c.Axis)),ax))>1e-7 or np.linalg.norm(np.cross(np.array(list(c.Center))-origin,ax))>1e-7:
                raise ConicalGap('Cone boundary circle is off axis')
            circles.append((float(np.array(list(c.Center))@ax),float(c.Radius)))
        if hi-lo<=1e-7:raise ConicalGap('Conical contact has no axial extent')
        radii=[]
        for z in [lo,hi]:
            values=[r for zz,r in circles if abs(zz-z)<1e-6]
            if not values or max(values)-min(values)>1e-7:raise ConicalGap('Full circular cone boundaries unavailable')
            radii.append(values[0])
        if min(radii)<=1e-7 or abs(radii[1]-radii[0])<=1e-7:raise ConicalGap('Nondegenerate truncated cone required')
        area=math.pi*sum(radii)*math.hypot(hi-lo,radii[1]-radii[0])
        if abs(f.Area-area)>max(1e-6,area*1e-7) or abs(patch['area_mm2']-area)>max(1e-6,area*1e-7):
            raise ConicalGap('Contact is not the complete positive-area conical annulus')
        rows.append(dict(interval_mm=[lo,hi],radii_mm=radii,area_mm2=area))
    point=origin+ax*((sum(rows[0]['interval_mm'])/2)-origin@ax)
    return dict(axis=ax.tolist(),point_mm=point.tolist(),geometry=rows[0],patch=patch)


def _annular_subset(common,patch,ax,origin):
    """Prove an existing full annular band inside an irregular cone patch.

    Candidate bands come only from measured coaxial circular boundary levels.
    Intersect each analytic band with the actual contact. Its entire analytic
    area must be present. No missing portion is filled or granted restraint.
    """
    import FreeCAD as A,Part
    levels=[]
    for edge in common.Edges:
        c=edge.Curve
        if type(c).__name__!='Circle':continue
        center=np.array(list(c.Center))
        if np.linalg.norm(np.cross(np.array(list(c.Axis)),ax))>1e-7 or np.linalg.norm(np.cross(center-origin,ax))>1e-7:
            raise ConicalGap('Cone boundary circle is off axis')
        z=float(center@ax);radius=float(c.Radius)
        existing=[(zz,r) for zz,r in levels if abs(z-zz)<1e-6]
        if existing:
            if any(abs(radius-r)>1e-7 for _,r in existing):raise ConicalGap('Inconsistent cone boundary radii')
        else:levels.append((z,radius))
    levels.sort()
    bands=sorted(zip(levels,levels[1:]),key=lambda pair:pair[1][0]-pair[0][0],reverse=True)
    for (lo,r0),(hi,r1) in bands:
        if hi-lo<=1e-7 or min(r0,r1)<=1e-7 or abs(r1-r0)<=1e-7:continue
        start=origin+ax*(lo-origin@ax)
        reference=Part.makeCone(r0,r1,hi-lo,A.Vector(*start),A.Vector(*ax))
        cone=next(f for f in reference.Faces if type(f.Surface).__name__=='Cone')
        measured=common.common(cone)
        area=math.pi*(r0+r1)*math.hypot(hi-lo,r1-r0)
        if not measured.Faces or any(type(f.Surface).__name__!='Cone' for f in measured.Faces):continue
        if abs(measured.Area-area)>max(1e-6,area*1e-7):continue
        missing=cone.cut(common).Area
        if missing>max(1e-6,area*1e-7):continue
        subpatch=dict(patch,area_mm2=measured.Area)
        point=origin+ax*((lo+hi)/2-origin@ax)
        result=dict(axis=ax.tolist(),point_mm=point.tolist(),geometry=dict(interval_mm=[lo,hi],radii_mm=[r0,r1],area_mm2=area),patch=subpatch)
        result['annular_subset']=dict(method='exact_common_full_annular_band',source_patch_area_mm2=common.Area,
            analytic_band_area_mm2=area,measured_common_area_mm2=measured.Area,interval_mm=[lo,hi],
            radii_mm=[r0,r1],missing_band_area_mm2=missing,measured_band_face_count=len(measured.Faces),
            physical_geometry_changed=False,missing_contact_added=False)
        return result
    raise ConicalGap('Contact is not the complete positive-area conical annulus; no complete measured annular sub-band proved')


def certificate(net,bilateral_null,a,b,af,bf):
    try:measured=measure(af,bf)
    except ConicalGap as original:
        from conical_subset import measure_subset
        try:measured=measure_subset(af,bf)
        except (ValueError,ArithmeticError) as exc:raise ConicalGap(str(original)+'; '+str(exc))
    row=net.row(a,b,measured['axis'],measured['point_mm'])
    residual=float(np.linalg.norm(row@bilateral_null))
    if not math.isfinite(residual) or residual>1e-9:
        raise ConicalGap('Independent bilateral axial restraint not established for conical contact')
    subset='contact_subset' in measured
    return dict(model='axially-restrained-measured-cone-subset-v1' if subset else 'axially-restrained-full-cone-v1',instances=[a,b],**measured,
                independent_axial_null_residual=residual,locks=['tx','ty','rx','ry'],
                preserved_freedom='Relative axial spin; no friction or torsional lock',
                proof='Independently verified nonnegative combinations of exact measured contact normals span both signs of all four transverse coordinates; independent axial restraint; spin unaffected' if subset else 'Full-circle nonpenetration with independent zero axial velocity at two distinct cone stations')
