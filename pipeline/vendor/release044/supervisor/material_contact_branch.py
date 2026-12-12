"""Explicit supplied-feature branch in the original full material layout.

This joins measured ideal interfaces to current material face/edge inequalities
for diagnostic solvers. It is NOT a complete finite gear-law implementation.
Every original unsupported pair remains listed, even when supplied features
exist. Production ModelAdapter.constraints continues refusing that model.
Rows/columns freeze within a Newton branch; migration requires rebuilding the
outer branch. Open rows use the independent full-volume release protocol.
"""
import copy
import time
import numpy as np
from .finite_model_adapter import ModelAdapter
from .material_contact import MaterialBoundary
from .material_edge_contact import MaterialEdgePair
from .material_surface_search import MaterialSurfaceSearch
from .material_release import MaterialReleaseValidator
from .sparse_unilateral import material_row


class UnresolvedMaterialBranch(ValueError):
    def __init__(self, report):
        super().__init__('Supplied material branch has unresolved current features')
        self.report=report


class SuppliedMaterialBranch:
    def __init__(self, adapter, bindings, state, *, deadline, gap_tolerance_mm=1e-9):
        if type(adapter) is not ModelAdapter:raise ValueError('Original complete measured model adapter required')
        self.adapter=adapter;self.deadline=deadline;self.gap_tolerance_mm=float(gap_tolerance_mm)
        if not np.isfinite(self.gap_tolerance_mm) or self.gap_tolerance_mm<=0:raise ValueError('Positive finite gap contract required')
        self.bindings=copy.deepcopy(list(bindings));self.contacts=[];self.selected=[];self.selections=[]
        self._boundaries={};self._searches={};self._check(state)
        couplings={c['id']:c for c in adapter.model['couplings']}
        unsupported={c['id']:c for c in adapter.unsupported};gaps=[]
        ids=[b.get('id') for b in self.bindings]
        if any(not isinstance(i,str) or not i for i in ids) or len(ids)!=len(set(ids)):
            raise ValueError('Unique explicit supplied-feature identities required')
        for binding in self.bindings:
            self._check(state);identity=binding['id'];pair=binding['coupling']
            if pair not in unsupported or unsupported[pair]['kind']!='finite_flank_pitch_normal':
                raise ValueError('Candidate must bind an original unsupported finite flank coupling')
            source,target=binding['source_body'],binding['target_body']
            if source==target or {source,target}!={p['body'] for p in couplings[pair]['patches']}:
                raise ValueError('Candidate body pair differs from original measured coupling')
            A,B=self._boundary(source),self._boundary(target)
            if binding['kind']=='vertex_face':
                search=self._searches.setdefault((source,target),MaterialSurfaceSearch(A,B))
                selected,report=search.select(state,binding['source_vertex'],identity=identity,deadline=deadline)
                self.selections.append(dict(id=identity,coupling=pair,selection=report))
                if selected is None:gaps.append(self.selections[-1]);continue
                contact=selected.contact
            elif binding['kind']=='skew_edges':
                contact=MaterialEdgePair(A,binding['source_nodes'],B,binding['target_nodes'],binding['orientation'],identity=identity)
                selected=None
                try:contact.evaluate(state)
                except ValueError as e:
                    gaps.append(dict(id=identity,coupling=pair,reason=str(e)));continue
            else:raise ValueError('Unsupported supplied material feature kind')
            self.contacts.append(contact);self.selected.append(selected)
        if gaps:raise UnresolvedMaterialBranch(dict(unresolved=gaps,supplied=len(self.bindings),bound=len(self.contacts),complete_contact_manifold=False))
        self.release_validator=MaterialReleaseValidator(self.contacts,gap_tolerance_mm=self.gap_tolerance_mm)
        self._check(state)

    def _check(self,state):
        if time.monotonic()>=self.deadline:raise TimeoutError('Supplied material branch deadline')
        u=np.asarray(state)
        if u.shape!=(self.adapter.size,) or not np.isfinite(u).all():raise ValueError('Complete original material state required')

    def _boundary(self,name):
        if name not in self.adapter.meshes:raise ValueError('Finite contact requires original deformable material body')
        if name not in self._boundaries:
            x,tri,tet,_,_=self.adapter.meshes[name]['arrays']
            self._boundaries[name]=MaterialBoundary.bind(x,tet,tri,offset=self.adapter.layout[name][0])
        return self._boundaries[name]

    def diagnostic_bilateral(self,state):
        self._check(state)
        # Do not remove redundant rows or change any ideal-joint physics.
        return list(self.adapter.ideal_joint_groups(state))

    def trial_rows(self,state):
        self._check(state)
        return [material_row(c,state,trial=True) for c in self.contacts]

    def final_rows(self,state):
        self._check(state);result=[]
        for contact,selected in zip(self.contacts,self.selected):
            row=material_row(contact,state,trial=True)
            if row['values_mm'][0]<=self.gap_tolerance_mm:
                if selected is not None:selected.final(state,self.deadline)
                row=material_row(contact,state,trial=False)
            # Positive old gaps alone prove nothing. The sparse solver MUST
            # use release_validator to replay full pair volumes and zero force.
            result.append(row)
        self._check(state);return result

    def coverage(self):
        pairs=sorted({b['coupling'] for b in self.bindings})
        return dict(full_material_dofs=self.adapter.size,supplied_rows=len(self.contacts),
            candidate_pairs=pairs,original_unsupported_couplings=copy.deepcopy(self.adapter.unsupported),
            original_ideal_joints=len(self.adapter.joints),original_fixed_dofs=len(self.adapter.prescribed),
            all_original_material_coordinates_retained=True,complete_contact_manifold=False,
            all_body_nonpenetration_certified=False,finite_seating_engagement_certified=False,
            physical_equilibrium=False,physical_strength=None,acceptance_complete=False)
