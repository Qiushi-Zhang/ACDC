"""Original measured model -> full finite material/rigid coordinates.

This DEVELOPMENT adapter preserves measured patches, body materials, external
anchor node sets and nominal internal motor wrench. It cannot silently drop an
unsupported coupling: the equilibrium constraint entrypoint refuses incomplete
models. Ideal-joint diagnostics are separately exposed and never acceptance.
Gear backlash/contact and finite CAD engagement still require their own tools.
"""
import copy,json
from dataclasses import replace
import numpy as np
from scipy import sparse
from .finite_bodies import MixedBodies
from .finite_patch_joint import Patch,Joint
from .finite_rigid import RigidPort,MotorTorque
from .finite_joint import ROWS,rotation_matrix


class IncompleteFiniteModel(ValueError):pass


class ModelAdapter:
    profile='DEVELOPMENT finite StVK/ideal-pose-joints/current-stator-axis-motor-v1'

    def __init__(self,model,meshes,quadrature,rotation_length=10.):
        self.model=copy.deepcopy(model);self.meshes=meshes;self._quadrature=quadrature;self.length=float(rotation_length)
        if self.length!=10.:raise ValueError('Preserve published 10mm work-conjugate scale')
        if model['policy']['element']!='C3D4' or model['policy']['nominal_mesh_mm']!=.6:raise ValueError('This development adapter retains the nominal0.6mm C3D4 profile')
        bodies=model['bodies'];names=[b['id'] for b in bodies]
        if len(names)!=len(set(names)) or not names:raise ValueError('Unique measured bodies required')
        if any(b['behavior'] not in ('deformable','rigid') for b in bodies):raise IncompleteFiniteModel('Unsupported body behavior')
        solids=[b for b in bodies if b['behavior']=='deformable'];rigids=[b for b in bodies if b['behavior']=='rigid']
        if set(meshes)!={b['id'] for b in solids}:raise ValueError('Exact deformable mesh coverage required')
        self.body={b['id']:b for b in bodies};self.layout={};self.specs=[];offset=0
        for b in solids:
            x,_,tet,_,_=meshes[b['id']]['arrays'];x=np.asarray(x,float);tet=np.asarray(tet)
            if x.ndim!=2 or x.shape[1]!=3 or not np.isfinite(x).all() or tet.ndim!=2 or tet.shape[1]!=4:raise ValueError('Whole C3D4 material mesh required')
            material=model['policy']['materials'][b['material']]
            self.layout[b['id']]=(offset,offset+x.size);offset+=x.size
            self.specs.append(dict(id=b['id'],behavior='deformable',xyz=x,tets=tet,E=material['E'],nu=material['nu']))
        for b in rigids:
            self.layout[b['id']]=(offset,offset+6);offset+=6
            self.specs.append(dict(id=b['id'],behavior='rigid',center_mm=b['center_mm']))
        self.size=offset;self._bulk=None;self._ports={};self.joints=[];self.unsupported=[];self.motor_loads=[]
        ids=[c['id'] for c in model['couplings']]
        if len(ids)!=len(set(ids)):raise ValueError('Unique measured coupling identities required')
        for c in model['couplings']:
            if len(c['patches'])!=2 or any(p['body'] not in self.body for p in c['patches']):raise ValueError('Two known material sides required')
            if c['kind'] not in ROWS:
                self.unsupported.append(dict(id=c['id'],kind=c['kind'],reason='No validated finite contact/geometry adapter'));continue
            # Nominal rows must agree with the original measured rule; no
            # name-based or approximate law selection is permitted.
            frame=rotation_matrix(c['frame']);T=np.zeros((6,6));T[:3,:3]=frame.T;T[3:,3:]=frame.T
            expected=T[list(ROWS[c['kind']])]
            if np.asarray(c['directions']).shape!=expected.shape or not np.allclose(c['directions'],expected,rtol=0,atol=1e-12):
                raise ValueError('Original nominal joint directions differ')
            ports=[self.port(p,c['point_mm']) for p in c['patches']]
            self.joints.append((c['id'],Joint(c['kind'],frame,*ports,self.length)))
        self.prescribed={};self.anchor_audit=[]
        if len(set(model['anchors']))!=len(model['anchors']):raise ValueError('Duplicate anchor reference')
        for ref in model['anchors']:
            name,number=ref.rsplit(':Face',1);face=int(number)
            if name not in meshes or face<1 or face>len(meshes[name]['bound']):raise ValueError('Unknown deformable anchor face')
            x,tri,_,_,ent=meshes[name]['arrays'];tag=meshes[name]['bound'][face-1]['mesh_entity']
            triangles=np.asarray(tri)[np.asarray(ent)==tag]
            if not len(triangles):raise ValueError('Empty original anchor face')
            nodes=np.unique(triangles);area=np.linalg.norm(np.cross(x[triangles[:,1]]-x[triangles[:,0]],x[triangles[:,2]]-x[triangles[:,0]]),axis=1).sum()/2
            if len(nodes)<3 or area<=1e-8:raise ValueError('Nonpositive measured anchor patch')
            columns=(3*nodes[:,None]+np.arange(3)).ravel()+self.layout[name][0]
            for col in columns:self.prescribed[int(col)]=0.
            self.anchor_audit.append(dict(face=ref,nodes=len(nodes),area_mm2=float(area),global_columns=columns.tolist()))
        assigned=set()
        for c in model['couplings']:
            if c['kind']!='supplied_motor_revolute':continue
            a,b=[p['body'] for p in c['patches']]
            if a in assigned or b in assigned or any(self.body[n]['behavior']!='rigid' for n in (a,b)):raise ValueError('Unique pair of supplied rigid motor bodies required')
            if a not in model['loads'] or b not in model['loads']:raise ValueError('Missing original motor wrench')
            f=np.asarray(model['loads'][a],float);g=np.asarray(model['loads'][b],float);axis=np.asarray(c['frame'],float)[:,2]
            if f.shape!=(6,) or g.shape!=(6,) or not np.isfinite(np.r_[f,g]).all():raise ValueError('Finite original motor wrench required')
            if np.max(abs(f+g))>1e-12 or np.linalg.norm(f[:3])>1e-12 or np.linalg.norm(np.cross(f[3:],axis))>1e-12:
                raise IncompleteFiniteModel('Only original equal/opposite axial motor torque has a finite load adapter')
            torque=float(f[3:]@axis*self.length)
            self.motor_loads.append(MotorTorque(self.port(c['patches'][0],c['point_mm']),self.port(c['patches'][1],c['point_mm']),axis,torque))
            assigned.update((a,b))
        if assigned!=set(model['loads']):raise IncompleteFiniteModel('Some original load lacks a finite virtual-work adapter')

    def port(self,patch,point):
        key=json.dumps([patch,list(point)],sort_keys=True)
        if key in self._ports:return self._ports[key]
        name=patch['body'];start,end=self.layout[name]
        if self.body[name]['behavior']=='rigid':
            result=RigidPort.bind(np.arange(start,end),self.body[name]['center_mm'],point,self.length)
        else:
            mesh=self.meshes[name];positions,weights,bary,ids=self._quadrature(mesh,patch)
            result=Patch.bind(mesh['arrays'][0],ids,bary,weights,point)
            if not np.allclose(positions,result.samples,atol=1e-9,rtol=0):raise ValueError('Measured patch interpolation changed')
            columns=result.columns+start;columns.flags.writeable=False;result=replace(result,columns=columns)
        self._ports[key]=result;return result

    def ideal_joint_groups(self,u):
        for identity,j in self.joints:
            yield dict(j.evaluate(u),id=identity)

    def constraints(self,u):
        if self.unsupported:raise IncompleteFiniteModel('Incomplete finite constraints: '+','.join(x['id'] for x in self.unsupported))
        return list(self.ideal_joint_groups(u))

    def energy(self,u,tangent=True,fields=False):
        if self._bulk is None:
            self._bulk=MixedBodies(self.specs)
            if self._bulk.size!=self.size or any((p['start'],p['end'])!=self.layout[n] for n,p in self._bulk.parts.items()):raise ArithmeticError('Material coordinate mapping changed')
        return self._bulk(u,tangent,fields)

    def external(self,u):
        u=np.asarray(u,float)
        if u.shape!=(self.size,) or not np.isfinite(u).all():raise ValueError('Finite complete state required')
        f=np.zeros(self.size);rows=[];cols=[];values=[]
        for motor in self.motor_loads:
            r=motor.evaluate(u);c=r['columns'];f[c]+=r['generalized_force_N']
            rows.extend(np.repeat(c,len(c)));cols.extend(np.tile(c,len(c)));values.extend(r['jacobian_N_per_mm'].ravel())
        return dict(generalized_force_N=f,jacobian_N_per_mm=sparse.coo_matrix((values,(rows,cols)),shape=(self.size,self.size)).tocsr())

    def coverage(self):
        return dict(development_profile=self.profile,body_count=len(self.layout),dofs=self.size,
                    ideal_joint_count=len(self.joints),unsupported=copy.deepcopy(self.unsupported),
                    explicit_anchor_faces=len(self.anchor_audit),prescribed_dofs=len(self.prescribed),
                    finite_motor_load_pairs=len(self.motor_loads),finite_CAD_engagement_certified=False,
                    strength_verdict=None,acceptance_complete=False)
