"""Full-material skew-edge contact row with both current volume/cone gates.

A selected smooth branch only: no complete contact manifold, pressure law,
parallel/endpoint treatment, equilibrium or strength claim. Every endpoint is
an original material node. Adjacent material fan volumes and BOTH current
outward edge normal cones are mandatory at final geometry validation.
"""
import numpy as np
from .material_contact import MaterialBoundary,MaterialVertexFace
from .contact_features import FeatureSurface
from .edge_contact import edge_gap,edge_gap_trial


class MaterialEdgePair:
    def __init__(self,source,edge_a,target,edge_b,orientation,*,identity):
        if not isinstance(source,MaterialBoundary) or not isinstance(target,MaterialBoundary):raise ValueError('Original material boundaries required')
        if not isinstance(identity,str) or not identity or orientation not in (-1,1):raise ValueError('Explicit identity and normal orientation required')
        if max(source.offset,target.offset)<min(source.offset+source.surface.positions.size,target.offset+target.surface.positions.size):raise ValueError('Distinct material bodies required')
        self.source=source;self.target=target;self.orientation=orientation;self.id=identity;self.edges=[];self.stars=[]
        for body,edge in ((source,edge_a),(target,edge_b)):
            edge=np.asarray(edge)
            if edge.shape!=(2,) or edge.dtype.kind not in 'iu' or edge[0]==edge[1] or any(int(i) not in body.surface.node_faces for i in edge):raise ValueError('Two original boundary edge nodes required')
            incident=sorted(body.surface.node_faces[int(edge[0])]&body.surface.node_faces[int(edge[1])])
            if len(incident)!=2:raise ValueError('Exactly two original edge boundary facets required')
            owners=np.flatnonzero(np.isin(body.tets,edge).sum(axis=1)==2)
            if not len(owners):raise ValueError('Complete original adjacent material fan required')
            nodes=np.unique(body.tets[owners]);tets=np.searchsorted(nodes,body.tets[owners]);faces=np.searchsorted(nodes,body.surface.faces[incident]);local_edge=np.searchsorted(nodes,edge);adj={}
            for i,f in enumerate(faces):
                for n in f:adj.setdefault(int(n),set()).add(i)
            face_owners=[]
            for f in faces:
                index=np.flatnonzero(np.isin(tets,f).sum(axis=1)==3)
                if len(index)!=1:raise ValueError('Unique original boundary-facet volume owner required')
                face_owners.append(int(index[0]))
            det=MaterialVertexFace.determinants(body.surface.positions[nodes],tets)
            if np.any(det==0):raise ValueError('Degenerate reference material fan')
            self.edges.append(edge.copy());self.stars.append(dict(nodes=nodes,tets=tets,faces=faces,adj=adj,edge=local_edge,reference_determinants=det,face_owners=face_owners,original_tets=owners))
        self.columns=np.r_[(source.offset+3*self.edges[0][:,None]+np.arange(3)).ravel(),(target.offset+3*self.edges[1][:,None]+np.arange(3)).ravel()]
        if len(set(self.columns))!=12:raise ValueError('Material edge columns alias')
        self.columns.flags.writeable=False

    def evaluate(self,u,*,trial=False):
        u=np.asarray(u,float)
        if u.ndim!=1 or np.max(self.columns)>=len(u) or not np.isfinite(u[self.columns]).all():raise ValueError('Complete finite material state required')
        points=np.vstack([b.positions(u,e) for b,e in zip((self.source,self.target),self.edges)])
        # An inactive old supporting line is only an algebraic trial map.
        # Current finite edges, both cones and adjacent volume guards remain
        # mandatory for every final CLOSED row. Release separately requires
        # exactly zero force and a complete current whole-volume pair proof.
        r=(edge_gap_trial if trial else edge_gap)(points,self.orientation)
        result=dict(id=self.id,contact_geometry_kind='material_skew_edge',gap_mm=r['gap_mm'],columns=self.columns,gradient=r['gradient'],hessian=r['hessian'],normal=r['normal'],edge_parameters=r['edge_parameters'],closest_points_mm=r['closest_points_mm'],algebraic_trial_only=bool(trial),finite_edges_verified=False,source_cone_verified=False,target_cone_verified=False,adjacent_volume_verified=False,all_participating_material_dofs_retained=True,no_initial_gap_subtraction=True,complete_contact_manifold_certified=False,material_equilibrium=False,strength_verdict=None)
        if trial:return result
        proofs=[];minimum=float('inf')
        for side,(body,star,parameter) in enumerate(zip((self.source,self.target),self.stars,r['edge_parameters'])):
            x=body.positions(u,star['nodes']);ratios=MaterialVertexFace.determinants(x,star['tets'])/star['reference_determinants']
            if not np.isfinite(x).all() or not np.isfinite(ratios).all() or ratios.min()<=1e-12:raise ValueError('Inverted or collapsed adjacent edge material volume')
            minimum=min(minimum,float(ratios.min()));surface=FeatureSurface(x,star['faces'],star['adj']);beta=np.zeros(3);face=star['faces'][0]
            beta[np.flatnonzero(face==star['edge'][0])[0]]=1-parameter;beta[np.flatnonzero(face==star['edge'][1])[0]]=parameter
            proof=surface.normal_certificate(0,beta,(-1 if side==0 else 1)*r['normal'],normal_tolerance=1e-8)
            if not proof['valid']:raise ValueError('Current material edge normal outside original convex solid cone')
            for f,owner in zip(star['faces'],star['face_owners']):
                v=x[f];n=np.cross(v[1]-v[0],v[2]-v[0]);inward=float(n@(x[star['tets'][owner]].mean(0)-v.mean(0)))
                if inward>=0:raise ValueError('Current edge boundary facet not outward to material owner')
            proofs.append(proof)
        return dict(result,finite_edges_verified=True,source_cone_verified=True,target_cone_verified=True,adjacent_volume_verified=True,minimum_adjacent_jacobian=minimum,both_normal_cone_certificates=proofs)
