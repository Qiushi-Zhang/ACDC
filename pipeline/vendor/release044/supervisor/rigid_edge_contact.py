"""Current skew-edge constraint with both original solid normal cones.

Rigid initialization ONLY. Edges are original volume-bound topology; current
closest points must lie strictly inside both finite edges. Parallel, endpoint,
concave or inadmissible-normal branches reject. No contact-force/pressure or
full material-equilibrium claim follows from this derivative primitive.
"""
import numpy as np
from .finite_rigid import RigidPort
from .edge_contact import edge_gap,edge_gap_trial
from .contact_features import FeatureSurface


class RigidEdgePair:
    def __init__(self,a,edge_a,columns_a,center_a,b,edge_b,columns_b,center_b,orientation):
        if not isinstance(a,FeatureSurface) or not isinstance(b,FeatureSurface) or orientation not in (-1,1):raise ValueError('Original volume-bound surfaces and explicit normal orientation required')
        if np.intersect1d(columns_a,columns_b).size:raise ValueError('Distinct original bodies required')
        self.surfaces=(a,b);self.edges=[];self.faces=[];self.ports=[];self.orientation=orientation
        for s,edge,cols,center in ((a,edge_a,columns_a,center_a),(b,edge_b,columns_b,center_b)):
            e=np.asarray(edge)
            if e.shape!=(2,) or e.dtype.kind not in 'iu' or e[0]==e[1] or any(int(v) not in s.node_faces for v in e):raise ValueError('Two distinct original boundary nodes required')
            incident=sorted(s.node_faces[int(e[0])]&s.node_faces[int(e[1])])
            if len(incident)!=2:raise ValueError('Original edge must have exactly two volume-bound incident facets')
            self.edges.append(e.copy());self.faces.append(incident[0]);self.ports.extend(RigidPort.bind(np.asarray(cols),center,s.positions[v]) for v in e)
        self.columns=np.union1d(columns_a,columns_b);self.local=[np.searchsorted(self.columns,p.columns) for p in self.ports]

    def evaluate(self,q,*,trial=False):
        states=[p.state(q) for p in self.ports];points=np.array([s['point'] for s in states])
        r=(edge_gap_trial if trial else edge_gap)(points,self.orientation)
        B=np.zeros((12,len(self.columns)))
        for i,(s,ix) in enumerate(zip(states,self.local)):B[3*i:3*i+3,ix]=s['jacobian'][:3]
        def hp(direction,multipliers):
            d=np.asarray(direction,float);m=np.asarray(multipliers,float)
            if d.shape!=self.columns.shape or m.shape!=(1,) or not np.isfinite(np.r_[d,m]).all():raise ValueError('Finite direction and scalar multiplier required')
            v=B.T@(r['hessian']@(B@d))
            for i,(port,state,ix) in enumerate(zip(self.ports,states,self.local)):v[ix]+=port.jacobian_direction(state,d[ix])[:3].T@r['gradient'][3*i:3*i+3]
            return m[0]*v
        result=dict(columns=self.columns.copy(),values_mm=np.array([r['gap_mm']]),jacobian=(r['gradient']@B)[None],hessian_product=hp,normal=r['normal'],edge_parameters=r['edge_parameters'],closest_points_mm=r['closest_points_mm'],algebraic_trial_only=bool(trial),both_finite_edges_verified=not trial,source_cone_verified=False,target_cone_verified=False,material_contact_law=False,complete_contact_manifold=False,no_initial_gap_subtraction=True)
        if trial:return result
        cert=[]
        for i,(surface,edge,face,t) in enumerate(zip(self.surfaces,self.edges,self.faces,r['edge_parameters'])):
            beta=np.zeros(3);f=surface.faces[face];beta[np.flatnonzero(f==edge[0])[0]]=1-t;beta[np.flatnonzero(f==edge[1])[0]]=t
            direction=states[2*i]['rotation'].T@((-1 if i==0 else 1)*r['normal'])
            proof=surface.normal_certificate(face,beta,direction,normal_tolerance=1e-8)
            if not proof['valid']:raise ValueError('Current skew-edge normal outside an original convex solid cone')
            cert.append(proof)
        result.update(source_cone_verified=True,target_cone_verified=True,normal_cone_certificates=cert)
        return result
