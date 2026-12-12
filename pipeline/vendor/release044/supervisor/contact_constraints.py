"""Work-conjugate material-point to finite-surface contact constraints.

Slave quadrature is tied to original FE interpolation. Master association is
searched on current finite facets every time. No initial gap is subtracted.
An edge or nonunique projection is a blocked smooth branch, not a welded patch.
"""
import numpy as np
from .finite_contact import project_surface,face_gap
from .surface_binding import current_facets


def evaluate(current,slave_nodes,slave_weights,master):
    current=np.asarray(current,float);sn=np.asarray(slave_nodes);sw=np.asarray(slave_weights,float)
    if current.ndim!=2 or current.shape[1]!=3 or sn.ndim!=1 or len(sn)<1 or sn.dtype.kind not in 'iu' or len(set(sn))!=len(sn):raise ValueError('Invalid slave material point')
    if sn.min()<0 or sn.max()>=len(current) or sw.shape!=sn.shape or not np.isfinite(sw).all() or sw.min() < -1e-12 or abs(sw.sum()-1)>1e-12:raise ValueError('Invalid slave interpolation')
    vertices=current_facets(master,current);point=sw@current[sn];projection=project_surface(point,vertices)
    if not projection['smooth_unique']:raise ValueError('Finite contact projection is not a unique smooth face interior')
    i=projection['facet_index'];mn=master['parents'][i]
    if np.intersect1d(sn,mn).size:raise ValueError('Contact sides cannot share material nodes')
    local=face_gap(point,vertices[i]);nodes=np.unique(np.r_[sn,mn]);columns=(3*nodes[:,None]+np.arange(3)).ravel()
    S=np.zeros((4,len(nodes)));S[0,np.searchsorted(nodes,sn)]=sw
    S[1:,np.searchsorted(nodes,mn)]=master['barycentric'][i]
    B=np.kron(S,np.eye(3))
    return dict(gap_mm=local['gap_mm'],columns=columns,gradient=local['gradient']@B,
                hessian=B.T@local['hessian']@B,facet_index=i,projected_barycentric=local['barycentric'],
                normal=local['normal'],no_initial_gap_subtraction=True)
