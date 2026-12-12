"""Measured finite-patch, frictionless seated connectors for compliant retainers.

The geometry is the installed geometry, not the installation path. Parts remain
elastic. A planar patch couples its mean normal translation and two mean tilts;
a cylindrical patch couples mean radial translations and transverse tilts. No
tangential translation or normal-axis spin is bonded. Opening, preload and
installation strain are outside this published linear seated convention.
"""
import math
import numpy as np

SUPPORTED = {'keyed_snap_fit', 'split_ring_groove'}

def planar_directions(normal):
    n=np.asarray(normal,float);n=n/np.linalg.norm(n)
    seed=np.eye(3)[np.argmin(abs(n))];u=np.cross(n,seed);u/=np.linalg.norm(u);v=np.cross(n,u)
    return np.array([np.r_[n,[0.,0.,0.]],np.r_[[0.,0.,0.],u],np.r_[[0.,0.,0.],v]])

def authorized(packet, connection):
    if connection['mechanism'] not in SUPPORTED:raise ValueError('Unsupported seated retainer')
    matches=[x for x in packet['interpretation'].get('compliant_connections',[]) if x['connection']==connection['id']]
    if len(matches)!=1:raise ValueError('Retainer lacks resolved installation model')
    proofs=[p for r in packet.get('prerequisites',[]) if r.get('method')=='bearing_support' and r.get('status')=='DECIDED' and r.get('verdict') in ('YES','NO')
            for p in r['evidence'].get('form_closure',[]) if p.get('evidence',{}).get('connection')==connection['id']]
    if len(proofs)!=1 or proofs[0].get('category')!='ENGINEERING' or proofs[0].get('verdict')!='YES':
        raise ValueError('Retainer lacks current measured installed form-closure proof')

def measure(shapes, c):
    """Measure all opposing positive-area contacts, independent of face names."""
    a,b=c['a'],c['b'];sa,sb=shapes[a],shapes[b]
    if any(len(s.Solids)!=1 or not s.isValid() for s in (sa,sb)):raise ValueError('Retainer requires valid single solids')
    if abs(sa.common(sb).Volume)>1e-7:raise ValueError('Retainer installed material overlap')
    records=[]
    for i,f in enumerate(sa.Faces,1):
        for j,g in enumerate(sb.Faces,1):
            if c['mechanism']=='surface_contact' and not any(set(pair)=={a+':Face'+str(i),b+':Face'+str(j)} for pair in c['mating_faces']):continue
            if not f.BoundBox.intersect(g.BoundBox):continue
            common=f.common(g)
            if common.Area<=1e-6:continue
            kind=type(f.Surface).__name__
            if kind!=type(g.Surface).__name__ or kind not in ('Plane','Cylinder','Cone'):
                raise ValueError('Unsupported retainer contact surface')
            for pf in common.Faces:
                if pf.Area<=1e-6:continue
                u0,u1,v0,v1=pf.ParameterRange;p=pf.valueAt((u0+u1)/2,(v0+v1)/2)
                nf=f.normalAt(*f.Surface.parameter(p));ng=g.normalAt(*g.Surface.parameter(p))
                if nf.dot(ng)>-1+1e-7:raise ValueError('Retainer normals are not opposing')
                point=list(pf.CenterOfMass);extra={'expected_area_mm2':float(pf.Area)}
                if kind=='Plane':
                    pts,tris=pf.tessellate(.003)
                    extra['footprint_3d']=[[list(pts[k]) for k in t] for t in tris]
                    directions=planar_directions(list(nf));law='seated_frictionless_planar_retainer'
                elif kind=='Cone':
                    # Complete conical band only. A partial cone cannot grant
                    # the same five averaged restraints as a full seat.
                    if abs(abs(u1-u0)-2*math.pi)>1e-7:raise ValueError('Partial conical contact requires its own adapter')
                    axis=f.Surface.Axis
                    if abs(abs(axis.z)-1)>1e-8:raise ValueError('Conical contact requires common Z axis')
                    if abs(pf.Area-f.Area)>1e-6*max(1.,pf.Area) or abs(pf.Area-g.Area)>1e-6*max(1.,pf.Area):raise ValueError('Conical contact must cover both complete selected faces')
                    point=list(f.CenterOfMass);directions=np.eye(6)[:5];law='seated_frictionless_cone'
                else:
                    axis=f.Surface.Axis
                    if abs(abs(axis.z)-1)>1e-8:raise ValueError('Retainer cylinder requires common Z axis')
                    center=list(f.Surface.Center);radius=float(f.Surface.Radius)
                    xy=np.array([list(pf.valueAt(float(u),(v0+v1)/2))[:2] for u in np.linspace(u0,u1,65)])-center[:2]
                    angles=np.unwrap(np.arctan2(xy[:,1],xy[:,0]));lo,hi=float(angles.min()),float(angles.max())
                    zlo,zhi=pf.BoundBox.ZMin,pf.BoundBox.ZMax
                    area=radius*(hi-lo)*(zhi-zlo)
                    # Reject irregular trims: a bounding UV rectangle is not a contact patch.
                    if hi-lo<=1e-9 or hi-lo>2*math.pi+1e-7 or abs(area-pf.Area)>1e-6*max(1.,pf.Area):
                        raise ValueError('Retainer cylinder needs rectangular angular/axial trim')
                    extra.update(axial_range_mm=[zlo,zhi],axis=[0,0,1],angular_sector={'center_xy':center[:2],'range_rad':[lo,hi]})
                    # The reference point must be on the cylinder axis. A
                    # centroid on a partial arc would incorrectly restrain spin.
                    point=[center[0],center[1],(zlo+zhi)/2]
                    directions=np.eye(6)[[0,1,3,4]];law='seated_frictionless_cylindrical_retainer'
                records.append(dict(id=c['id']+'_contact_'+str(len(records)),connection=c['id'],kind=law,point_mm=point,
                    directions=directions.tolist(),area_mm2=float(pf.Area),patches=[dict(body=n,faces=[k],**extra) for n,k in ((a,i),(b,j))]))
    if not records and c['mechanism']!='surface_contact':raise ValueError('No positive-area seated retainer contacts')
    return records
