"""Nominal distal screw shortening, with stock facts kept separate from CAD.

This is a geometric fabrication convention, not a machining-force or damaged-
thread model. The existing nominal full-shank thread convention is retained;
installed engagement, head seating and driver access are separate obligations.
"""
import math

def check(shape, measured, schedule, stock):
    def result(status,reason,**e):return dict(status=status,model='nominal-distal-shank-cut-v1',reason=reason,**e)
    if not schedule:return result('UNRESOLVED','Shortened screw requires an explicit screw_schedule row')
    if schedule.get('modification')!='distal_shank_cut':return result('UNRESOLVED','Shortened screw requires modification=distal_shank_cut')
    values={}
    for key in ('stock_length_mm','finished_overall_length_mm'):
        try:v=float(schedule[key])
        except (KeyError,ValueError,TypeError):return result('REJECTED_INPUT','Missing/invalid '+key)
        if not math.isfinite(v) or v<=0:return result('REJECTED_INPUT','Nonpositive/nonfinite '+key)
        values[key]=v
    if measured.get('status')!='PASS':return result('UNRESOLVED','Nominal countersunk geometry not measured')
    dims=measured['dimensions_mm'];length=dims['length'];stock_length=values['stock_length_mm']
    if abs(values['finished_overall_length_mm']-length)>.05:return result('REJECTED_INPUT','Finished-length declaration differs from measured CAD')
    if any(k not in stock for k in ('length','diameter','head_diameter','head_height','drive_size','material')):
        return result('UNRESOLVED','Source-bound stock geometry/material/drive facts required')
    if abs(stock['length']-stock_length)>.05:return result('NO','Declared stock length differs from verified product')
    if length>=stock_length-.05:return result('NO','Distal cut requires strictly longer stock')
    if any(abs(dims[k]-stock[k])>.05 for k in ('diameter','head_diameter','head_height')):
        return result('NO','Shortening cannot change the stock head or shank diameter')
    if len(shape.Solids)!=1 or not shape.isValid():return result('UNRESOLVED','Valid single screw solid required')
    import FreeCAD as A
    from translation_contacts import interval
    axis=A.Vector(*measured['axis']);lo,hi=measured['shank_interval_mm'];hlo,hhi=measured['head_interval_mm']
    slo,shi=interval(shape,axis)
    tol=1e-6
    if abs(hi-hlo)<tol and abs(slo-lo)<tol and abs(shi-hhi)<tol:tip=lo;join=hi
    elif abs(lo-hhi)<tol and abs(shi-hi)<tol and abs(slo-hlo)<tol:tip=hi;join=lo
    else:return result('UNRESOLVED','Head/shank/end intervals do not establish a distal straight cut')
    if abs(join-tip)<=tol:return result('NO','Cut removes the entire shank')
    end=[]
    for i,f in enumerate(shape.Faces,1):
        if type(f.Surface).__name__!='Plane':continue
        a,b=interval(f,axis)
        if abs(a-tip)>tol or abs(b-tip)>tol:continue
        normal=f.normalAt(*f.Surface.parameter(f.CenterOfMass))
        if abs(abs(normal.dot(axis))-1)>1e-7:continue
        end.append((i,f))
    area=math.pi*(dims['diameter']/2)**2
    if len(end)!=1 or abs(end[0][1].Area-area)>1e-6*max(1.,area):
        return result('UNRESOLVED','Distal end is not a complete normal shank disk')
    return result('CERTIFIED','Measured nominal distal shortening',stock_length_mm=stock_length,
        finished_length_mm=length,removed_length_mm=stock_length-length,cut_face=end[0][0],cut_area_mm2=area,
        preserved_dimensions={k:dims[k] for k in ('diameter','head_diameter','head_height')},
        limitations=['Ideal deburred square cut; no burr, heat, work-hardening or thread-start damage calculation.',
          'Nominal thread representation retained; no claim of measured supplier thread-root geometry.',
          'Stock procurement counts one original unit; mass and FEM use the finished CAD.'])
