"""Consistent finite-patch integration on original linear surface elements.

Clips triangles at axial bounds and straight-flank pitch-radius bounds, or
against tessellated measured planar footprints. Integrates quadratic rigid-fit
moments with three-point triangle quadrature. Parent FE shape functions are
retained at every quadrature point; there is no centroid-only patch membership.
"""
import numpy as np
from scipy import linalg
from functools import lru_cache
from fem import rigid

RADIAL_AREA_REL_ERROR = 0.001

def clip(poly,normal,offset):
    if not len(poly):return poly
    out=[];previous=poly[-1];a=previous[:3]@normal-offset
    if abs(a)<=1e-12:a=0.
    for current in poly:
        b=current[:3]@normal-offset
        if abs(b)<=1e-12:b=0.
        # Classification and intersection use the same boundary. Comparing to
        # -epsilon but intersecting zero can extrapolate outside the segment.
        if (a>=0)!=(b>=0):
            f=a/(a-b);out.append(previous+f*(current-previous))
        if b>=0:out.append(current)
        previous=current;a=b
    return np.asarray(out)

def radial_clips(poly,band):
    """Exact annulus intersection for a straight vertical flank triangle."""
    xy=poly[:,:2];center=np.array(band['axis_xy_mm']);rlo,rhi=band['radii_mm']
    distances=np.linalg.norm(xy[:,None]-xy[None,:],axis=2);i,j=np.unravel_index(distances.argmax(),distances.shape)
    # A zero-area polygon can remain when clipping exactly at a face endpoint.
    if distances[i,j]<1e-12:return []
    direction=(xy[j]-xy[i])/distances[i,j];perp=np.array([-direction[1],direction[0]])
    if np.ptp(xy@perp)>1e-6:raise ValueError('Curved/non-vertical FEM flank needs a separate integration adapter')
    d=(xy[i]-center)@perp
    if abs(d)>=rhi:return []
    upper=np.sqrt(max(0,rhi*rhi-d*d));lower=np.sqrt(max(0,rlo*rlo-d*d)) if abs(d)<rlo else 0.
    intervals=[(-upper,-lower),(lower,upper)] if lower>0 else [(-upper,upper)]
    out=[];n=np.r_[direction,0.];base=center@direction
    for lo,hi in intervals:
        p=clip(poly,n,base+lo);p=clip(p,-n,-base-hi)
        if len(p)>=3:out.append(p)
    return out

@lru_cache(maxsize=8)
def circle_planes(count):
    angles=(np.arange(count)+.5)*(2*np.pi/count)
    return np.column_stack([np.cos(angles),np.sin(angles),np.zeros(count)])


def area_of(poly):
    if len(poly)<3:return 0.
    v=poly[:,:3]-poly[0,:3]
    return float(np.linalg.norm(np.cross(v[1:-1],v[2:]),axis=1).sum()/2)


def polygonal_band(poly, normals, offsets, outer, inner):
    """Clip an outer disk polygon and subtract a convex hole in disjoint pieces."""
    projected=poly[:,:3]@normals.T-offsets
    if np.any(projected.min(axis=0)>outer):return []
    for i in np.flatnonzero(projected.max(axis=0)>outer):
        poly=clip(poly,-normals[i],-offsets[i]-outer)
        if len(poly)<3:return []
    if inner<=0:return [poly]
    projected=poly[:,:3]@normals.T-offsets
    if np.any(projected.min(axis=0)>=inner):return [poly]
    parts=[]
    for i in np.flatnonzero(projected.max(axis=0)>inner):
        outside=clip(poly,normals[i],offsets[i]+inner)
        if len(outside)>=3:parts.append(outside)
        poly=clip(poly,-normals[i],-offsets[i]-inner)
        if len(poly)<3:break
    return parts


def bounded_radial_clips(poly,band):
    """Bound the clipped area on the original FE facet without inverting XY."""
    low,high=band['radii_mm']
    if not 0<=low<high:raise ValueError('Invalid finite contact band')
    xy=poly[:,:2]-band['axis_xy_mm']
    farthest=np.linalg.norm(xy,axis=1).max()
    if farthest<=low:return [],0.
    # Only numerically collinear facets use the existing straight-line clipper.
    spread=np.linalg.svd(xy-xy.mean(axis=0),compute_uv=False)
    if len(spread)<2 or spread[1]<=1e-12:return radial_clips(poly,band),0.
    # A plane separating the facet from the inner circle is sufficient.
    direction=xy.mean(axis=0)
    norm=np.linalg.norm(direction)
    if farthest<=high and (low==0 or norm>0 and np.min(xy@(direction/norm))>=low):
        return [poly],0.
    source_area=area_of(poly)
    for count in (64,128,256,512,1024,2048):
        normals=circle_planes(count)
        offsets=normals[:,:2]@band['axis_xy_mm']
        inset=np.cos(np.pi/count)
        pieces=polygonal_band(poly,normals,offsets,high*inset,low)
        outer=polygonal_band(poly,normals,offsets,high,low*inset)
        lower=sum(area_of(p) for p in pieces)
        upper=sum(area_of(p) for p in outer)
        if lower>upper+1e-10*max(1.,source_area):
            raise ValueError('Contact band area bounds inverted')
        error=max(0.,upper-lower)
        if error<=RADIAL_AREA_REL_ERROR*source_area/4:break
    return pieces,error


def surface_facets(mesh,patch):
    """Clipped material triangles with original FE parent interpolation."""
    xyz,tri,tet,vol,ent=mesh['arrays'];tags=[mesh['bound'][i-1]['mesh_entity'] for i in patch['faces']]
    triangles=tri[np.isin(ent,tags)];facets=[];parents=[];radial_error=0.
    projection=np.array([[1.,0,0],[0,1.,0]])
    fp=np.asarray(patch.get('footprint_xy',[]))
    if 'footprint_3d' in patch:
        if len(fp):raise ValueError('Ambiguous contact footprint')
        fp3=np.asarray(patch['footprint_3d'],float)
        if fp3.ndim!=3 or fp3.shape[1:]!=(3,3) or not np.isfinite(fp3).all():raise ValueError('Invalid spatial contact footprint')
        e=fp3[0,1]-fp3[0,0];e/=np.linalg.norm(e);normal=np.cross(e,fp3[0,2]-fp3[0,0]);normal/=np.linalg.norm(normal)
        if np.max(abs((fp3-fp3[0,0])@normal))>1e-6:raise ValueError('Nonplanar contact footprint')
        projection=np.array([e,np.cross(normal,e)]);fp=fp3@projection.T
    fp_min=fp.min(axis=1) if len(fp) else None;fp_max=fp.max(axis=1) if len(fp) else None
    for nodes in triangles:
        vertices=xyz[nodes];poly=np.concatenate((vertices,np.eye(3)),axis=1)
        if 'axial_range_mm' in patch:
            axis=np.asarray(patch['axis']);lo,hi=patch['axial_range_mm'];poly=clip(poly,axis,lo);poly=clip(poly,-axis,-hi)
        if len(poly)<3:continue
        polys=[poly]
        if 'angular_sector' in patch:
            s=patch['angular_sector'];lo,hi=s['range_rad'];origin=np.r_[s['center_xy'],0.]
            if not 0<hi-lo<=2*np.pi+1e-7:raise ValueError('Invalid cylinder angular trim')
            # Each sector is convex (<= pi); their interiors do not overlap.
            boundaries=np.linspace(lo,hi,max(1,int(np.ceil((hi-lo)/np.pi)))+1);polys=[]
            for start,end in zip(boundaries[:-1],boundaries[1:]):
                n0=np.array([-np.sin(start),np.cos(start),0.]);n1=np.array([np.sin(end),-np.cos(end),0.])
                p=clip(poly,n0,origin@n0);p=clip(p,n1,origin@n1)
                if len(p)>=3:polys.append(p)
        if 'radial_band' in patch:
            b=patch['radial_band'];lo,hi=b['axial_range_mm'];poly=clip(poly,np.array([0,0,1]),lo);poly=clip(poly,np.array([0,0,-1]),-hi)
            if len(poly)<3:continue
            polys,error=bounded_radial_clips(poly,b)
            radial_error+=error
        if len(fp):
            clipped=[]
            for poly in polys:
                coords=poly[:,:3]@projection.T;lo=coords.min(axis=0);hi=coords.max(axis=0)
                candidates=np.flatnonzero(np.all(fp_max>=lo-1e-8,axis=1)&np.all(fp_min<=hi+1e-8,axis=1))
                for i in candidates:
                    v=fp[i];edge1=v[1]-v[0];edge2=v[2]-v[0];orient=np.sign(edge1[0]*edge2[1]-edge1[1]*edge2[0])
                    if not orient:continue
                    p=poly
                    for a,b in zip(v,np.roll(v,-1,axis=0)):
                        e=b-a;n2=orient*np.array([-e[1],e[0]]);p=clip(p,n2@projection,a@n2)
                        if len(p)<3:break
                    if len(p)>=3:clipped.append(p)
            polys=clipped
        for p in polys:
            for i in range(1,len(p)-1):
                verts=p[[0,i,i+1]];area=np.linalg.norm(np.cross(verts[1,:3]-verts[0,:3],verts[2,:3]-verts[0,:3]))/2
                if area<1e-14:continue
                facets.append(verts);parents.append(nodes)
    if not facets:raise ValueError('Empty integrated finite patch '+patch['body']+str(patch['faces']))
    facets=np.asarray(facets)
    if radial_error:
        xyz=facets[:,:,:3]
        measured=float(np.linalg.norm(np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]),axis=1).sum()/2)
        if radial_error>RADIAL_AREA_REL_ERROR*measured:
            raise ValueError(f'Contact-band integration uncertainty {radial_error:.6g} mm² exceeds the bounded area budget on {patch["body"]}{patch["faces"]}')
    return facets[:,:,:3],facets[:,:,3:],np.asarray(parents)

def quadrature(mesh,patch):
    """Original clipped material samples for linear or finite rigid-fit ports."""
    vertices,barycentric,parents=surface_facets(mesh,patch)
    gauss=np.array([[2/3,1/6,1/6],[1/6,2/3,1/6],[1/6,1/6,2/3]])
    qs=[];ws=[];bs=[];ns=[]
    for v,b,nodes in zip(vertices,barycentric,parents):
        verts=np.concatenate((v,b),axis=1)
        area=np.linalg.norm(np.cross(verts[1,:3]-verts[0,:3],verts[2,:3]-verts[0,:3]))/2
        q=gauss@verts;qs.extend(q[:,:3]);bs.extend(q[:,3:]);ws.extend([area/3]*3);ns.extend([nodes]*3)
    return np.asarray(qs),np.asarray(ws),np.asarray(bs),np.asarray(ns)

def integrate(mesh,patch,center):
    positions,weights,bary,node_ids=quadrature(mesh,patch)
    xyz=mesh['arrays'][0]
    nodes,indices=np.unique(node_ids,return_inverse=True);indices=indices.reshape(-1,3)
    Z=rigid(positions,center).reshape(-1,3,6)
    H=np.einsum('qki,qkj,q->ij',Z,Z,weights,optimize=True);P=np.zeros((6,3*len(nodes)))
    for i in range(3):
        for c in range(3):
            np.add.at(P,(np.arange(6)[:,None],3*indices[:,i][None,:]+c),Z[:,c,:].T*(weights*bary[:,i]))
    if np.linalg.cond(H)>1e12:raise ValueError('Integrated patch has deficient rigid-fit rank')
    Q=linalg.solve(H,P,assume_a='pos');error=np.max(abs(Q@rigid(xyz[nodes],center)-np.eye(6)))
    if error>1e-7:raise ValueError('Patch failed exact rigid-motion reproduction')
    area=float(weights.sum())
    if 'expected_area_mm2' in patch and abs(area-patch['expected_area_mm2'])/patch['expected_area_mm2']>.08:
        raise ValueError('Meshed contact footprint differs from measured CAD area by >8%: '+patch['body']+str(patch['faces'])+' '+str(area)+' vs '+str(patch['expected_area_mm2']))
    return (3*nodes[:,None]+np.arange(3)).ravel(),Q,area
