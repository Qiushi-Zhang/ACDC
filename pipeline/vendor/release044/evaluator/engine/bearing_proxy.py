"""Measured158 bearing representation gate, shared by admission and support.

Names and face numbers do not classify geometry. Split coplanar/cylindrical
faces are permitted; the complete material must equal the measured annulus.
A geometric mismatch is a submission violation. CAD/kernel failures propagate
as evaluator errors, never as a manufactured design rejection.
"""
import math
import numpy as np
import FreeCAD as A, Part
from bearing_nominal_cad import cylinder, interval

LENGTH_EPS=1e-5
VOLUME_EPS=1e-6  # same annular equality metric as preceding bearing adapter
AXIS_EPS=1e-7

def volume(shape):
    if not shape.isNull() and not shape.isValid():
        raise ValueError('Invalid bearing-proxy CAD Boolean')
    value=float(shape.Volume)
    if not math.isfinite(value) or value < 0:
        raise ValueError('Invalid bearing-proxy volume')
    return value

def measure_pair(shapes,bearing):
    axis=np.asarray(bearing['axis']['direction'],dtype=float)
    origin=np.asarray(bearing['axis']['origin_mm'],dtype=float)
    if not np.isfinite(axis).all() or not np.isfinite(origin).all() or abs(np.linalg.norm(axis)-1)>AXIS_EPS:
        raise ValueError('Bearing-proxy measurement requires a finite unit axis')
    rows=[];issues=[]
    def issue(instance,reason,**evidence):
        issues.append(dict(path='rotational_support.json/bearings/'+bearing['bearing_id'],
            bearing_id=bearing['bearing_id'],instance=instance,rule='plain_cylindrical_annuli',
            reason=reason,measurement=evidence))
    for key in ('inner_ring','outer_ring'):
        name=bearing[key]['instance'];shape=shapes[name]
        if not shape.isValid() or len(shape.Solids)!=1 or volume(shape)<=0:
            issue(name,'Bearing ring must be one valid positive-volume solid');continue
        kinds=[type(face.Surface).__name__ for face in shape.Faces]
        if any(kind not in ('Plane','Cylinder') for kind in kinds):
            issue(name,'Bearing ring must have only cylindrical walls and flat ends; chamfers, fillets and detailed raceways are prohibited',surface_types=kinds);continue
        cs=[cylinder(face) for face in shape.Faces if type(face.Surface).__name__=='Cylinder']
        if not cs:
            issue(name,'Bearing ring has no measured cylindrical walls');continue
        if any(np.linalg.norm(np.cross(c['axis'],axis))>AXIS_EPS or
               np.linalg.norm(np.cross(np.asarray(c['center_mm'])-origin,axis))>LENGTH_EPS for c in cs):
            issue(name,'Cylindrical walls must be coaxial with the declared bearing axis');continue
        if any(np.linalg.norm(np.cross(list(face.Surface.Axis),axis))>AXIS_EPS
               for face in shape.Faces if type(face.Surface).__name__=='Plane'):
            issue(name,'Flat end faces must be perpendicular to the bearing axis');continue
        lo,hi=interval(shape,axis.tolist())
        rlo=min(c['radius_mm'] for c in cs);rhi=max(c['radius_mm'] for c in cs)
        if not all(math.isfinite(v) for v in (lo,hi,rlo,rhi)):
            raise ValueError('Non-finite measured bearing dimensions')
        if rlo<=0 or hi-lo<=LENGTH_EPS or rhi-rlo<=LENGTH_EPS:
            issue(name,'Bearing ring must have a positive bore, width and radial thickness');continue
        start=origin+axis*(lo-origin@axis)
        ideal=Part.makeCylinder(rhi,hi-lo,A.Vector(*start),A.Vector(*axis)).cut(
              Part.makeCylinder(rlo,hi-lo,A.Vector(*start),A.Vector(*axis)))
        from material_boolean import differences
        check=differences(shape,ideal,VOLUME_EPS,label='Bearing proxy '+name)
        extra=check['a_minus_b_mm3'];missing=check['b_minus_a_mm3']
        row=dict(instance=name,inner_radius_mm=rlo,outer_radius_mm=rhi,
                 interval_mm=[lo,hi],surface_types=kinds,extra_volume_mm3=extra,
                 missing_volume_mm3=missing,equality_tolerance_mm3=VOLUME_EPS)
        rows.append(row)
        if extra+missing>VOLUME_EPS:
            issue(name,'Complete bearing solid differs from a plain cylindrical annulus',dimensions=row)
    if len(rows)==2:
        inner,outer=rows
        if inner['outer_radius_mm']>=outer['inner_radius_mm']-LENGTH_EPS:
            issue(None,'Inner and outer rings require a protected positive radial separation')
        if max(abs(a-b) for a,b in zip(inner['interval_mm'],outer['interval_mm']))>LENGTH_EPS:
            issue(None,'Both rings must have the same axial interval and flat end planes')
    return dict(bearing_id=bearing['bearing_id'],geometry_model='plain_cylindrical_annuli',rings=rows),issues

def validate_all(ctx):
    measurements=[];issues=[]
    for bearing in ctx['documents']['rotational_support.json']['bearings']:
        measured,errors=measure_pair(ctx['shapes'],bearing)
        measurements.append(measured);issues.extend(errors)
    return measurements,issues
