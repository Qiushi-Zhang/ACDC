"""Domain check for constant axial-normal projection on an analytic face."""
import math

def constant_projection(kind,surface_axis,load_axis,samples):
    if not samples or not all(math.isfinite(x) for x in samples):
        raise ArithmeticError('Missing/nonfinite contact normal measurements')
    if kind=='Plane':return min(samples)
    if kind not in ('Cylinder','Cone'):return None
    def unit(a):
        if len(a)!=3 or not all(math.isfinite(x) for x in a):raise ArithmeticError('Invalid analytic axis')
        n=math.sqrt(sum(x*x for x in a))
        if n==0:raise ArithmeticError('Zero analytic axis')
        return [x/n for x in a]
    a,b=unit(surface_axis),unit(load_axis)
    dot=sum(x*y for x,y in zip(a,b))
    # Cone/cylinder normals have constant projection only along their axis.
    cross=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    if math.sqrt(sum(x*x for x in cross))>1e-7:return None
    if max(samples)-min(samples)>1e-7:raise ArithmeticError('Constant analytic projection has inconsistent samples')
    return min(samples)
