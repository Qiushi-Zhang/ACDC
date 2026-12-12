"""Solve a condensed seated elastic model modulo *unloaded* rigid motions.

No springs, pins, penalties or physical reactions are introduced. The null
space of the actual constraint operator is removed only when the prescribed
load is orthogonal to it. Full, unreduced equilibrium is checked afterwards.
"""
import warnings
import numpy as np
from scipy import linalg


class LoadedMechanism(ValueError):
    """The prescribed load does work along an unconstrained mode."""


def split_modes(G, F):
    G=np.asarray(G,float);F=np.asarray(F,float)
    if G.ndim!=2 or F.shape!=(G.shape[1],) or not np.isfinite(G).all() or not np.isfinite(F).all():
        raise ValueError('Invalid constraint/load dimensions or nonfinite entries')
    # Normalize rows for rank classification, not for the physical equations.
    norm=np.linalg.norm(G,axis=1);A=G[norm>1e-14]/norm[norm>1e-14,None]
    _,s,vh=linalg.svd(A,full_matrices=True)
    if np.any((s>1e-10)&(s<1e-7)):
        raise ArithmeticError('Rigid rank near numerical boundary')
    rank=int(np.sum(s>1e-8));Q=vh[:rank].T;Z=vh[rank:].T
    residual=float(np.max(np.abs(A@Z))) if A.size and Z.size else 0.
    projection=float(np.linalg.norm(Z.T@F));relative=projection/max(1.,float(np.linalg.norm(F)))
    if residual>1e-9:raise ArithmeticError('Rigid null certificate failed')
    return Q,Z,dict(rank=rank,nullity=Z.shape[1],null_residual=residual,
        null_load_norm=projection,null_load_relative=relative,load_compatible=relative<=1e-10)


def solve(S,G,F,gram):
    S=np.asarray(S,float);G=np.asarray(G,float);F=np.asarray(F,float);gram=np.asarray(gram,float)
    m=G.shape[0]
    if S.shape!=(m,m) or gram.shape!=(m,m) or not all(np.isfinite(a).all() for a in (S,gram)):
        raise ValueError('Invalid condensed matrices')
    if not np.allclose(S,S.T,rtol=1e-9,atol=1e-12) or not np.allclose(gram,gram.T,rtol=1e-9,atol=1e-12):
        raise ValueError('Nonsymmetric condensed matrices')
    Q,Z,cert=split_modes(G,F)
    if not cert['load_compatible']:
        raise LoadedMechanism('Prescribed load excites a free mode; no static seated equilibrium')
    if m:
        ev,V=linalg.eigh(gram);scale=max(1e-30,float(ev[-1]))
        if ev[0]<-scale*1e-10:raise ValueError('Invalid constraint Gram matrix')
        keep=ev>scale*1e-11;T=V[:,keep]/np.sqrt(ev[keep])
    else:T=np.zeros((0,0))
    # Redundant constraint rows may be removed only if they annihilate both
    # compliance and body coupling. Check against the unprojected equations.
    sr=T.T@S@T;gr=T.T@G@Q
    if sr.size and np.min(linalg.eigvalsh((sr+sr.T)/2)) < -1e-10*max(1.,np.linalg.norm(sr,2)):
        raise ArithmeticError('Negative elastic compliance')
    n=Q.shape[1]
    M=np.block([[sr,-gr],[-gr.T,np.zeros((n,n))]])
    rhs=np.r_[np.zeros(sr.shape[0]),-Q.T@F]
    if M.size:
        with warnings.catch_warnings():
            warnings.simplefilter('error',linalg.LinAlgWarning)
            sol=linalg.solve(M,rhs,assume_a='sym')
        lam=T@sol[:sr.shape[0]];q=Q@sol[sr.shape[0]:]
    else:lam=np.zeros(m);q=np.zeros(G.shape[1])
    if not np.isfinite(lam).all() or not np.isfinite(q).all():raise ArithmeticError('Nonfinite global solution')
    ir=float(np.linalg.norm(-S@lam+G@q)/max(1e-12,np.linalg.norm(S@lam),np.linalg.norm(G@q)))
    rr=float(np.linalg.norm(G.T@lam-F)/max(1e-12,np.linalg.norm(F)))
    gauge=float(np.linalg.norm(Z.T@q))
    # A deterministic alternate representative proves that changing the gauge
    # neither changes interface displacement nor external work.
    delta=Z@np.linspace(.1,.3,Z.shape[1]) if Z.shape[1] else np.zeros_like(q)
    variation=float(np.linalg.norm(G@delta)/max(1.,np.linalg.norm(G)*np.linalg.norm(delta)))
    work_variation=float(abs(F@delta)/max(1.,np.linalg.norm(F)*np.linalg.norm(delta)))
    if max(ir,rr)>1e-5 or max(variation,work_variation)>1e-9:
        raise ArithmeticError('Unreduced assembly equilibrium or gauge invariance failed')
    cert.update(interface_relative_residual=ir,rigid_equilibrium_relative_residual=rr,
        gauge_coordinate_residual=gauge,gauge_interface_variation=variation,gauge_work_variation=work_variation,
        independent_constraints=T.shape[1],physical_constraints_added=0,
        displacement_unique=not bool(Z.shape[1]),
        interpretation='Conditional seated stress; free-mode coordinates are a numerical gauge, not physical supports')
    return lam,q,Z,cert
