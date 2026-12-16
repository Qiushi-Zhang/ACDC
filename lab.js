import {fallback} from "./soft.js"
import * as T from './three.module.min.js'
import {transfer,spacing,wrist,delta,path} from './kin.mjs'
const $=s=>document.querySelector(s),V=(...p)=>new T.Vector3(...p),{PI,cos,sin,atan2,hypot}=Math,rad=PI/180
let view=$('#view'),renderer
try{renderer=new T.WebGLRenderer({antialias:true,alpha:true})}catch(e){renderer=fallback()}
view.prepend(renderer.domElement);renderer.setPixelRatio(Math.min(devicePixelRatio,2))
let scene=new T.Scene(),cam=new T.OrthographicCamera(-1,1,1,-1,1,5000)
scene.add(new T.HemisphereLight(0xffffff,0xa9bfcc,1.9))
for(let [x,y,z,p] of [[4,7,5,2.3],[-3,2,-4,1.6]]){let l=new T.DirectionalLight(0xffffff,p);l.position.set(x,y,z);scene.add(l)}
let O=0xef7927,B=0x203746,C=0x008c84,M=0xaebfc8,S=0xe0e8eb,K=0x101f2a,Y=0xffb657
let root,labels,ghost,step,center,span,az,el,zoom,t=0,playing=true,rate=1,index,see=false,ann=true
function group(g,x=0,y=0,z=0){let a=new T.Group;g.add(a);a.position.set(x,y,z);return a}
function mesh(g,geo,c,x,y,z,edge=true){let a=new T.Mesh(geo,new T.MeshStandardMaterial({color:c,metalness:c===M?.55:.23,roughness:.48}));a.position.set(x,y,z);g.add(a)
if(edge){let e=new T.LineSegments(new T.EdgesGeometry(geo,30),new T.LineBasicMaterial({color:0x182f39,transparent:true,opacity:.3}));a.add(e)}return a}
function box(g,x,y,z,w,h,d,c){return mesh(g,new T.BoxGeometry(w,h,d),c,x,y,z)}
function cyl(g,x,y,z,r,l,c,axis='z'){let m=mesh(g,new T.CylinderGeometry(r,r,l,40),c,x,y,z);if(axis==='z')m.rotation.x=PI/2;if(axis==='x')m.rotation.z=PI/2;return m}
function ball(g,p,r,c){return mesh(g,new T.SphereGeometry(r,16,12),c,...p,false)}
function rod(g,r,c){let obj=cyl(g,0,0,0,r,1,c,'y');return (a,b)=>{let v=V(...b).sub(V(...a));obj.position.copy(V(...a).lerp(V(...b),.5));obj.scale.y=v.length();obj.quaternion.setFromUnitVectors(V(0,1,0),v.normalize())}}
function plate(g,shape,z,d,c){return mesh(g,new T.ExtrudeGeometry(shape,{depth:d,bevelEnabled:false,curveSegments:32}),c,0,0,z)}
function hole(sh,x,y,r){let h=new T.Path;h.absarc(x,y,r,0,PI*2,true);sh.holes.push(h)}
function capsule(l,r){let sh=new T.Shape;sh.absarc(0,0,r,PI/2,PI*1.5,false);sh.absarc(l,0,r,-PI/2,PI/2,false);sh.closePath();return sh}
function motor(g,x,y,z,r,l,axis='z'){let a=group(g,x,y,z);if(axis==='x')a.rotation.y=PI/2;if(axis==='y')a.rotation.x=-PI/2
cyl(a,0,0,0,r,l,B);for(let s of [-1,1])cyl(a,0,0,s*l*.43,r*1.03,l*.14,K)
cyl(a,0,0,l*.29,r*1.02,l*.065,O);for(let j=0;j<4;j++)cyl(a,r*.74*cos(j*PI/2),r*.74*sin(j*PI/2),-l*.52,r*.07,l*.05,M);return a}
function tag(name,g,p,x,y){labels.push({name,g,p,x,y})}
function stats(o){$('#stats').innerHTML=Object.entries(o).map(([k,v])=>'<div>'+k+'<b>'+v+'</b></div>').join('')}
function check(a,b){$('#check').innerHTML='<b>'+a+'</b>'+b}
function cup(g,x,y,z,s=1){let q=group(g,x,y,z);q.scale.setScalar(s);cyl(q,0,-6,0,4,12,M,'y');cyl(q,0,-12,0,6,4,K,'y');mesh(q,new T.CylinderGeometry(4,10,6,32),K,0,-17,0)}
function sleeveY(g,x,y,z,r,b,d,c){let o=ring(g,0,0,0,r,b,d,c);o.rotation.x=-PI/2;o.position.set(x,y-d/2,z);return o}
function drill(g,x,y,z,w,h,d,axis,holes,c){
let a=axis==='x'?d:w,b=axis==='x'?h:d,l=axis==='x'?w:h
let sh=new T.Shape;sh.moveTo(-a/2,-b/2);sh.lineTo(a/2,-b/2);sh.lineTo(a/2,b/2);sh.lineTo(-a/2,b/2);sh.closePath()
for(let [u,r] of holes)hole(sh,u,0,r)
let o=plate(g,sh,0,l,c);o.position.set(x,y,z)
if(axis==='x'){o.rotation.y=PI/2;o.position.x-=l/2}else{o.rotation.x=-PI/2;o.position.y-=l/2}return o}
function first(){
center=V(0,49,18);span=404
let base=box(root,0,-84,12,260,8,196,B);for(let x of [-117,117]){box(root,x,37,-48,14,234,12,B);box(root,x,37,11,13,234,13,B);box(root,x,110,29,12,36,30,B);box(root,x,-18,11,10,12,120,B)}
box(root,0,6,-48,236,28,12,B);motor(root,0,6,-68,21,28);cyl(root,0,6,-43,6,22,M)
let crank=group(root,0,6,-32),r=76*80/hypot(80,70)
plate(crank,capsule(r,8),0,7,O);cyl(crank,0,0,8,5,4,M);cyl(crank,r,0,13,4,14,M);cyl(crank,r,0,17,5,8,K)
let arm=group(root,0,-70,-19),sh=capsule(175,9),slot=capsule(153,5.15);let h=new T.Path;h.absarc(14,0,5.15,PI/2,PI*1.5);h.absarc(169,0,5.15,-PI/2,PI/2);h.closePath();sh.holes.push(h);hole(sh,0,0,4);plate(arm,sh,0,8,C)
box(root,0,-70,-33,20,20,18,B);cyl(root,0,-70,-18,3.95,24,M);cyl(root,0,-70,-5,7,3,O)
let guide=new T.Shape;guide.moveTo(-117,-20);guide.lineTo(117,-20);guide.lineTo(117,98);guide.lineTo(-117,98);guide.closePath()
let track=new T.Path;track.moveTo(-85.15,0);track.lineTo(-85.15,64);track.absarc(-64,64,21.15,PI,PI/2,true);track.lineTo(64,85.15);track.absarc(64,64,21.15,PI/2,0,true);track.lineTo(85.15,0);track.absarc(80,0,5.15,0,-PI,true);track.lineTo(74.85,64);track.absarc(64,64,10.85,0,PI/2);track.lineTo(-64,74.85);track.absarc(-64,64,10.85,PI/2,PI);track.lineTo(-74.85,0);track.absarc(-80,0,5.15,0,-PI,true);guide.holes.push(track);ghost.push(plate(root,guide,0,8,M))
for(let x of [-109,109])for(let y of [-9,87])cyl(root,x,y,10,3,5,K)
let X=group(root),tool=group(root)
for(let y of [101,119]){cyl(root,0,y,32,4,236,M,'x');drill(X,0,y,32,36,13,13,"x",[[0,4.1]],B)}
box(X,0,110,42,36,30,8,C)
for(let x of [-11,11]){drill(X,x,110,51,12,26,12,"y",[[0,3.1]],B);cyl(tool,x,65,51,3,122,M,'y')}
box(tool,0,0,51,36,13,16,C);box(tool,0,127.5,51,34,5,10,C)
cyl(tool,0,0,14,3,63,M);for(let z of [-15,4])cyl(tool,0,0,z,5,8,O)
box(tool,0,0,72,14,12,28,B);cup(tool,0,-6,83)
let load=box(root,-80,-36,83,30,20,24,O)
for(let x of [-80,80])box(root,x,-63,83,46,34,34,M)
box(root,0,-35,83,78,90,31,B);box(root,0,12,83,78,4,31,Y)
tag('Crank',crank,[r,0,0],.12,.25);tag('Guide slot',root,[64,80,8],.84,.29);tag('Roller',tool,[0,0,5],.14,.69);tag('60 mm barrier',root,[0,14,95],.83,.81)
check('Track closure','3,601 poses · 160 mm stroke · 80 mm lift · 64 mm straight approach. 20 mm clearance. The workpiece resets between cycles.')
return t=>{let {x,y,a,q}=transfer((t+(PI+Math.atan(80/70))/(2*PI))%1);crank.rotation.z=a;arm.rotation.z=PI/2-q;X.position.x=x;tool.position.set(x,y,0);let start=PI+Math.atan(80/70),end=3*PI-start;let carry=t<=(end-start)/(2*PI);load.position.set(carry?x:80,carry?y-36:-36,83)
stats({'Crank angle':(a/rad).toFixed(0)+'°','X position':x.toFixed(1)+' mm','Lift':y.toFixed(1)+' mm'})}}

function third(roll=false){
center=V(0,24,0);span=255
let frame=group(root),outer=group(frame),inner=group(outer)
cyl(frame,0,-63,0,52,8,B,'y');for(let j=0;j<8;j++)cyl(frame,43*cos(j*PI/4),-58,43*sin(j*PI/4),2.7,2,M,'y')
for(let j of [-1,1]){
let support=box(frame,j*41,-33,0,7,52,19,B);ghost.push(support)
let bearing=ring(frame,0,0,0,9,4.1,7,M);bearing.rotation.y=PI/2;bearing.position.set(j*41-3.5,0,0);cyl(outer,j*38,0,0,4,12.9,O,'x')}
motor(frame,-51,0,0,13,13,'x')
for(let a of [0,PI]){let sh=new T.Shape;sh.absarc(0,0,37,a-1.41,a+1.41);sh.absarc(0,0,29,a+1.41,a-1.41,true);sh.closePath()
let cradle=plate(outer,sh,-5,10,C);cradle.rotation.x=PI/2;cradle.position.set(0,5,0)}
for(let j of [-1,1]){
ring(outer,0,0,j*33,8,3.9,10,B);cyl(inner,0,0,j*23.97,3.8,29.94,M);cyl(inner,0,0,j*16,6,8,O)}
motor(outer,0,0,-47,11,16);ring(outer,0,0,-38.5,7,3.9,1,B)
cyl(inner,0,0,0,15,14,S,'y');cyl(inner,0,24,0,7,39,B,'y');cyl(inner,0,45,0,19,6,M,'y')
for(let j=0;j<6;j++)cyl(inner,14*cos(j*PI/3),48,14*sin(j*PI/3),1.8,2,K,'y')
cyl(inner,0,68,0,5,40,M,'y');box(inner,0,100,0,25,24,25,O)
ball(inner,[0,0,0],4,Y);ghost.push(inner.children[4],inner.children[5])
tag('Outer motor',frame,[-51,0,0],.13,.36);tag('Moving motor',outer,[0,0,-45],.83,.3);tag('Pivot',inner,[0,0,0],.82,.69);tag('Load center',inner,[0,100,0],.26,.17)
if(roll){span=313;motor(root,0,-86,0,36,30,"y");cyl(root,0,-69,0,21,4,O,"y");tag("Roll",root,[0,-85,24],.5,.81)}check('Intersecting axes','5,751 angle pairs · pivot drift below 0.001 mm. The revised ideal motor housing fits the 60 mm radius. Actual motor fit and torque are unverified.')
return t=>{let [a,b]=wrist(t);if(roll)frame.rotation.y=sin(2*PI*t)*1.4;outer.rotation.x=a*rad;inner.rotation.z=b*rad;stats({...(roll?{'Base roll':deg(frame.rotation.y)}:{}),'Outer angle':a.toFixed(1)+'°','Inner angle':b.toFixed(1)+'°','Load moment':(4.905*.1*hypot(sin(b*rad),sin(a*rad)*cos(b*rad))).toFixed(3)+' N·m'});$('#stats div:last-child').title='Payload only, moment magnitude about pivot'}}
function fourth(){
center=V(0,-168,0);span=884
let base=cyl(root,0,121,0,164,15,B,'y');ghost.push(base)
let platform=group(root),rot=group(platform)
cyl(platform,0,0,0,47,10,C,'y');motor(platform,0,-17,0,19,25,'y');cyl(rot,0,-34.25,0,8,9.5,M,'y');box(rot,0,-43,0,78,8,28,B)
for(let s of [-1,1])cup(rot,s*25,-47,0,1.2)
box(rot,0,-82,0,95,22,42,O);box(rot,31,-82,0,9,23,43,Y)
let arms=delta(0,350,0).map(({c,s,pair})=>{
let [p]=pair(0),a=group(root,...p);a.rotation.y=-atan2(s,c)
box(a,0,57,-39,28,116,12,M);motor(a,0,0,-56,22,30);cyl(a,0,0,-16.55,5.94,48.9,M)
let lever=group(a);let sh=capsule(170,13);hole(sh,0,0,6);hole(sh,170,0,6);plate(lever,sh,-8,16,C);cyl(lever,0,0,10.55,11,5,O);cyl(lever,170,0,0,6,46,M)
let links=[]
for(let j of [-22,22]){
let end=pair(j)[2];let joint=group(platform,end[0],0,end[2]);ball(joint,[0,0,0],8,M);ball(lever,[170,0,j],8,M)
links.push([j,rod(root,4,K),rod(root,6,O),rod(root,6,O)])}
let mount=group(platform,46*c,0,46*s);mount.rotation.y=-atan2(s,c);box(mount,-4,0,0,13,8,42,S)
return {lever,links}})
tag('Base drive',root,[148,0,21],.81,.19);tag('170 mm arm',arms[1].lever,[95,0,0],.15,.3);tag('Parallel rods',arms[0].lever,[170,0,0],.87,.54);tag('Yaw motor',platform,[0,-17,0],.2,.81)
check('Inverse kinematics','Rod length error below 0.001 mm at 12,493 sampled XYZ positions. The three shoulder angles come from the commanded platform position. Yaw uses a separate shaft.')
return t=>{let [x,y,z,q]=path(t);platform.position.set(x,-y,z);rot.rotation.y=q
delta(x,y,z).forEach(({b,pair},i)=>{let {lever,links}=arms[i];lever.rotation.z=-b;for(let [j,r,u,v] of links){let [,e,f]=pair(j);let at=fraction=>e.map((n,k)=>n+fraction*(f[k]-n));r(at(.02),at(.98));u(at(.023),at(.06));v(at(.94),at(.977))}})
stats({'X / Z (mm)':Math.round(x)+' / '+Math.round(z),'Drop':Math.round(y)+' mm','Yaw':Math.round(q/rad)+'°'})}}


const tau=2*PI, wave=t=>(1-cos(t*tau))/2,mm=x=>x.toFixed(1)+' mm',deg=x=>(x/rad).toFixed(1)+'°'
function setup(s,x=0,y=0,z=5){span=s;center=V(x,y,z)}
function ring(g,x,y,z,r,b,d,c){let sh=new T.Shape;sh.absarc(0,0,r,0,tau);hole(sh,0,0,b);let obj=plate(g,sh,z-d/2,d,c);obj.position.set(x,y,z-d/2);return obj}
function pin(g,x,y,z,r=4,l=8){cyl(g,x,y,z,r,l,M);cyl(g,x,y,z+l/2+.6,r*1.37,1.2,K);cyl(g,x,y,z+l/2+1.6,r*.64,1,S)}
function beam(g,L,z,c,r=7,d=6){let sh=capsule(L,r);hole(sh,0,0,r===5?2.55:r*.43);hole(sh,L,0,r===5?2.55:r*.43);return plate(g,sh,z,d,c)}
function bar(g,L,z,c,r=7){let b=group(g);beam(b,L,z,c,r);return (x,y,a)=>{b.position.set(x,y,0);b.rotation.z=a;return b}}
function backplate(x,y,w,h,z=-10){let m=box(root,x,y,z,w,h,6,B);ghost.push(m);for(let i of [-1,1])for(let j of [-1,1])cyl(root,x+i*(w/2-6),y+j*(h/2-6),z+3.7,2,1.4,M)}
function gear(g,n,z,c,inside=false,scale=1){
let o=group(g,0,0,z),r=n,base=r*cos(20*rad),pts=[],inv=a=>Math.tan(a)-a
let half=R=>PI/(2*n)+(inside?.055:-.055)/n+inv(20*rad)-inv(Math.acos(Math.min(1,base/R)))
let lo=inside?r-1.54:r-2.35,hi=inside?r+2.35:r+1.54
let push=(R,a)=>pts.push(new T.Vector2(R*cos(a),R*sin(a)))
for(let j=0;j<n;j++){let a=tau*j/n
for(let i=0;i<=8;i++){let R=lo+(hi-lo)*i/8;push(R,a-half(R))}
push(hi,a)
for(let i=8;i>=0;i--){let R=lo+(hi-lo)*i/8;push(R,a+half(R))}
push(lo,a+PI/n)}
let sh=new T.Shape(pts)
if(inside){sh=new T.Shape;sh.absarc(0,0,r+8,0,tau);sh.holes.push(new T.Path(pts))}else{hole(sh,0,0,4.05);if(r>17)for(let i=0;i<6;i++)hole(sh,r*.59*cos(tau*i/6),r*.59*sin(tau*i/6),.18*r)}
plate(o,sh,0,9,c);o.scale.set(scale,scale,1);cyl(o,inside?r+5:r*.45,0,9.6,1.4,1,Y);return o}
function gears(id){
let sym=id==='E7',gr=id==='M3',n=sym||gr?24:40,d=20+n
if(sym||gr)d=48
setup(gr?222:184,0,gr?33:0)
backplate(0,0,128,40);let a=gear(root,gr||sym?24:20,0,O),b=gear(root,n,0,C)
a.position.x=-d/2;b.position.x=d/2;motor(root,-d/2,0,-25,16,24)
for(let x of [-d/2,d/2])pin(root,x,0,3,3.94,30)
let left=group(root,-24,0),right=group(root,24,0)
if(gr||sym)for(let [g,i] of [[left,-1],[right,1]]){let q=group(g);q.rotation.z=PI/2;beam(q,gr?73:45,11,i===1?C:O,9.4);pin(q,gr?73:45,0,14,3,8);if(gr){cyl(q,73,0,24,8,14,K);cyl(q,73,0,32,4,2,M)}}
tag('Input',root,[-d/2,0,10],.15,.23);tag(gr?'Jaw roller':'Output',gr?right:b,gr?[0,73,28]:[n*.7,0,9],.83,.24)
return t=>{let u=gr?(.29-.45*wave(t)):sym?.32*sin(tau*t):tau*t*2;a.rotation.z=left.rotation.z=u;b.rotation.z=PI/n-u*(gr||sym?1:20/n);right.rotation.z=-u
stats(gr?{'Opening':mm(32+146*sin(u)),'Jaw angle':deg(u)}:{'Input':deg(u),'Output':deg(b.rotation.z-PI/n)})}}
function planetary(straight=false){
setup(180)
if(straight){
let R=gear(root,48,0,B,true);ghost.push(R);let carrier=group(root);beam(carrier,24,-8,C)
let p=gear(carrier,24,0,O);p.position.x=24;pin(carrier,24,0,1,2.96,19);let tip=group(p,24,0);pin(tip,0,0,14,2,7)
cyl(carrier,0,0,-6,2.95,6,M);motor(root,0,0,-23,14,28);box(root,0,0,-12,112,6,3,M);ring(root,0,0,-6,55,51,12,B)
tag('Fixed 48T',root,[-50,0,0],.16,.27);tag('Tracer',tip,[0,0,17],.81,.29)
let l=rod(root,.65,Y);l([-48,0,22],[48,0,22])
return t=>{let a=tau*t;carrier.rotation.z=a;p.rotation.z=-2*a;stats({'Travel coordinate':mm(48*cos(a)),'Straight stroke':'96 mm'})}}
let prev=root
for(let k=0;k<2;k++){
let z=20*k,a=gear(root,18,z,O),r=gear(root,54,z,B,true);ghost.push(r);r.rotation.z=PI/54;let arm=group(root,0,0,z),p=[]
for(let j=0;j<3;j++){let g=group(arm);g.rotation.z=tau*j/3;let m=gear(g,18,0,C);m.position.x=36;p.push(m);beam(g,36,11,M,6);pin(g,36,0,9,2.5,17)}
cyl(arm,0,0,20,3.92,18,M)
arm.userData.mover=u=>{a.rotation.z=u;arm.rotation.z=u/4;p.forEach(b=>b.rotation.z=PI/18-3*u/4)}
if(!k)prev=arm;else root.userData.last=arm
}
motor(root,0,0,-19,20,30);cyl(root,0,0,2.5,3.94,13,M)
for(let j=0;j<6;j++)cyl(root,59*cos(j*PI/3),59*sin(j*PI/3),15,2,36,M)
tag('Fixed ring',root,[58,0,28],.82,.25);tag('Carrier',root.userData.last,[27,0,36],.2,.75)
return t=>{prev.userData.mover(t*tau*4);root.userData.last.userData.mover(t*tau);stats({'Reduction':'4 × 4 = 16','Output':deg(t*PI/2)})}}
function cycloid(){
setup(188);let disk=group(root),out=group(root),pts=[],N=12,R=60,e=2.4
for(let j=0;j<1056;j++){let a=j*tau/1056,x=R*cos(a)-e*cos(N*a),y=R*sin(a)-e*sin(N*a),u=R*cos(a)-N*e*cos(N*a),v=R*sin(a)-N*e*sin(N*a),l=hypot(u,v);pts.push(new T.Vector2(x-5.004*u/l,y-5.004*v/l))}
let sh=new T.Shape(pts);hole(sh,0,0,15.04)
ring(root,0,0,-7,69,13,6,B);motor(root,0,0,-24,21,24)
for(let i=0;i<N;i++){let x=R*cos(i*tau/N),y=R*sin(i*tau/N);cyl(root,x,y,4,5,16,M);cyl(root,x,y,13,2,2,B)}
for(let i=0;i<6;i++){let x=34*cos(i*tau/6),y=34*sin(i*tau/6);hole(sh,x,y,6.41);cyl(out,x,y,11,4,20,O);pin(out,x,y,21,2,5)}
plate(disk,sh,0,10,C);ring(disk,0,0,5,15,10.04,10,M);let drive=group(root);cyl(drive,e,0,5,10,11,O);cyl(drive,0,0,-6.25,6,11.5,B);ring(out,0,0,19,41,28,6,M);ghost.push(out.children.at(-1))
tag('Eccentric',drive,[e,0,10],.16,.28);tag('Output pin',out,[34,0,19],.84,.7)
return t=>{let a=t*tau*3;drive.rotation.z=a;disk.position.set(e*cos(a),e*sin(a),0);disk.rotation.z=out.rotation.z=-a/11;stats({'Eccentricity':'2.4 mm','Output':deg(-a/11)})}}
function belt(remote){
setup(258,0,remote?16:0);backplate(0,0,184,35)
let wheels=[]
for(let x of [-72,72]){let g=group(root,x,0);wheels.push(g);cyl(g,0,0,4,20,10,C);cyl(g,0,0,10,21,2,M);cyl(g,10,0,12,3,2,O);pin(g,0,0,6.5,3.94,27)}
motor(root,-72,0,-27,17,30)
for(let i of [-1,1]){box(root,0,i*21,4,144,2,9,K);let sh=new T.Shape,a=i>0?-PI/2:PI/2;sh.absarc(0,0,22,a,a+PI);sh.absarc(0,0,20.01,a+PI,a,true);sh.closePath();plate(root,sh,-.5,9,K).position.x=i*72}
let mark=box(root,0,21,8.65,4,1.8,.3,O)
if(remote){let q=group(wheels[1]);q.rotation.z=PI/2;beam(q,68,13,O,9.5);pin(q,68,0,16,3,10)}
tag('Drive',root,[-72,0,10],.18,.26);tag(remote?'Remote link':'Driven pulley',wheels[1],remote?[0,68,22]:[0,0,12],.82,.75)
return t=>{let a=remote?.87*sin(t*tau):t*tau;wheels.forEach(m=>m.rotation.z=a);let dist=(20*a+72+288+42*PI)%(288+42*PI),z=21*PI
if(dist<144)mark.position.set(72-dist,21,8.65)
else if(dist<144+z){let q=(dist-144)/21;mark.position.set(-72-21*sin(q),21*cos(q),8.65);mark.rotation.z=q}
else if(dist<288+z){mark.position.set(-72+dist-144-z,-21,8.65);mark.rotation.z=0}
else{let q=(dist-288-z)/21;mark.position.set(72+21*sin(q),-21*cos(q),8.65);mark.rotation.z=q}
if(dist<144)mark.rotation.z=0;stats({'Shaft angle':deg(a),'Belt pitch length':mm(288+40*PI)})}}


function fixtures(id){
if(id==='E4'){
setup(180);let g=group(root);for(let i of [-1,1]){cyl(g,36*i,0,0,10,70,M,'x');box(g,13*i,11,0,20,4,5,O);cyl(g,i*59,0,0,14,7,B,'x');box(g,i*59,14,0,7,3,5,O)}
let sh=new T.Shape;sh.absarc(0,0,22,0,tau);let path=new T.Path;path.absarc(0,0,10,1.82,tau+1.32);path.lineTo(2.5,13);path.lineTo(-2.5,13);path.closePath();sh.holes.push(path)
let sleeve=plate(g,sh,0,50,C);sleeve.rotation.y=PI/2;sleeve.position.x=-25;ghost.push(sleeve)
tag('Key',g,[-13,12,0],.27,.22);tag('Sleeve',g,[20,20,0],.76,.76)
return t=>{g.rotation.x=tau*t;stats({'Shaft Ø':'20 mm','Key engagement':'20 mm'})}}
if(id==='E9'){
setup(279,72,8);box(root,0,0,0,10,94,57,B)
for(let i of [-1,1])for(let j of [-1,1])cyl(root,6,i*35,j*20,5,5,M,'x')
box(root,80,17,0,150,7,47,C);for(let s of [-1,1]){let sh=new T.Shape;sh.moveTo(5,13.5);sh.lineTo(5,-32);sh.lineTo(124,13.5);sh.closePath();plate(root,sh,s*16-2,4,C)}
cyl(root,141,23,0,12,5,M,'y');let arrow=new T.ArrowHelper(V(0,-1,0),V(141,80,0),54,O,11,9);root.add(arrow);tag('Bolt group',root,[5,-35,20],.18,.73);tag('Tool load',root,[141,26,0],.77,.27)
return t=>{let F=50*wave(t);arrow.setLength(12+F,8,7);arrow.position.y=38+F;stats({'Applied force':F.toFixed(1)+' N','Root moment':(.141*F).toFixed(2)+' N·m'})}}
setup(254,16,38);let fold=id==='E8'
box(root,-35,-9,0,70,9,62,B);if(fold){box(root,15,-9,0,30,9,27,B);box(root,-21,17,0,10,43,24,B);box(root,-15,38,0,6,12,23,B);box(root,25,-2.3,0,12,4.5,22,B)}
for(let s of [-1,1]){let z=s*23;box(root,-7,-.25,z,30,8.5,10,B);ring(root,0,10,z,12,5,10,M)}
let leaf=group(root,0,10);cyl(leaf,0,0,0,4.94,62,M);cyl(leaf,0,0,0,10,34,C);box(leaf,50,0,0,89,8,32,C);pin(leaf,87,0,0,3,35)
if(fold){box(root,25,2.75,0,14,6.5,25,O);box(root,-9,38,0,10,12,25,O)}
tag('Pivot',root,[0,10,26],.2,.31);tag(fold?'Folded stop':'Leaf',fold?root:leaf,fold?[-4,38,0]:[75,0,0],.77,.26)
return t=>{let a=wave(t)*PI/2;leaf.rotation.z=a;stats({'Opening':deg(a),'Tip rise':mm(87*sin(a))})}}
function linkage(id){
let lift=id==='M6',osc=id==='E5',l=osc?24:86,d=osc?94:76,b=osc?82:76,r=osc?64:86
setup(300,6,36);backplate(0,0,138,28);motor(root,-d/2,0,-23,12,23)
let A=bar(root,l,0,O),B1=bar(root,r,0,C),P=bar(root,b,10,M)
for(let x of [-d/2,d/2])pin(root,x,0,-2,2.94,18)
let g=group(root);for(let x of [0,b])pin(g,x,0,10,3,18)
if(!osc){box(g,b/2,9,18,b+28,5,20,B);if(lift)box(g,b/2,21,18,46,19,19,O)}
tag('Drive',root,[-d/2,0,7],.18,.68);tag('Coupler',g,[b*.6,0,16],.8,.22)
return t=>{let a=osc?t*tau:(lift? .24+1.23*wave(t):.7+1.7*wave(t)),x=l*cos(a)-d/2,y=l*sin(a),h=hypot(d/2-x,y),q=osc?atan2(-y,d/2-x)+Math.acos((h*h+b*b-r*r)/(2*h*b)):0,u=atan2(y+b*sin(q),x+b*cos(q)-d/2)
A(-d/2,0,a);B1(d/2,0,u);P(x,y,q);g.position.set(x,y,0);g.rotation.z=q;stats({'Drive':deg(a),[osc?'Rocker':'Platform height']:osc?deg(u):mm(y)})}}
function radial(id){
let N={M9:2,M10:3,M12:6}[id],deploy=N===6,R=22,L=60
setup(250);let turn=group(root)
cyl(root,0,0,-17,95,6,B);ring(turn,0,0,0,39,5.08,6,C);motor(root,0,0,-35,20,29);pin(root,0,0,-9,5,24)
let nodes=[]
for(let i=0;i<N;i++){
let a=i*tau/N,g=group(root);g.rotation.z=a
let part=group(g),move=bar(g,L,6,M,5),p=group(turn,R*cos(a),R*sin(a));pin(p,0,0,7,2.5,12)
box(g,62,0,21,68,10,7,B);box(part,0,0,28.25,13,16,7.5,C);for(let s of [-1,1])box(part,0,s*6.6,21,13,2.8,7,C);box(part,0,0,16,13,16,3,C);cyl(part,0,0,11,2.45,13,M)
if(!deploy)box(part,-12,0,38,36,12,12,O);else cyl(part,0,0,36,8,8,O)
let mount=box(g,92,0,4,6,13,40,B);nodes.push({part,move,p})}
tag('Drive plate',turn,[0,25,2],.15,.27);tag('Guided head',nodes[0].part,[0,0,33],.84,.67)
return t=>{let q=(id==='M9'?1.25+1.37*wave(t):1.10+.54*sin(t*tau)),x=R*cos(q)+Math.sqrt(L*L-(R*sin(q))**2)
turn.rotation.z=q;nodes.forEach(({part,move})=>{part.position.x=x;move(R*cos(q),R*sin(q),atan2(-R*sin(q),x-R*cos(q)))})
stats({'Driver':deg(q),[deploy?'Tip circle Ø':'Aperture Ø']:mm(2*(deploy?x:x-30))})}}
function diff(){
setup(260);backplate(0,0,158,98,-20)
let blocks=[]
for(let s of [-1,1]){box(root,s*60,0,-8,10,136,10,M);let g=group(root,s*60,0);box(g,0,0,1.75,22,20,9.5,C);pin(g,0,0,13,4,20);blocks.push(g)}
box(root,0,0,-9,11,116,11,M)
let g=group(root);box(g,0,0,2,21,22,11,O);pin(g,0,0,12,4,24);let rocker=group(g)
let sh=capsule(160,9);for(let x of [10,130]){let h=new T.Path;h.absarc(x,0,4.2,PI/2,1.5*PI);h.absarc(x+20,0,4.2,-PI/2,PI/2);h.closePath();sh.holes.push(h)}hole(sh,80,0,4.05);plate(rocker,sh,10,8,B).position.x=-80
tag('Left slide',blocks[0],[0,0,21],.18,.26);tag('Moving pivot',g,[0,0,23],.68,.76)
return t=>{let l=30*sin(tau*t),r=30*cos(tau*t),q=atan2(r-l,120);g.position.y=(r+l)/2;rocker.rotation.z=q;blocks[0].position.y=l;blocks[1].position.y=r;stats({'Mean lift':mm(g.position.y),'Tilt':deg(q)})}}
function rcm(){
setup(265,0,8)
let g=group(root),sh=new T.Shape;sh.absarc(0,0,87,.27,PI-.27);sh.absarc(0,0,71,PI-.27,.27,true);sh.closePath();plate(g,sh,0,10,C)
for(let s of [-1,1]){let x=s*48;let a=PI/2+s*.52;for(let r of [64,94]){let x=r*cos(a),y=r*sin(a);cyl(root,x,y,5,6.96,10,M);pin(root,x,y,0,3,20)}
let q=group(root);q.rotation.z=a;box(q,79,0,-8,55,16,9,B)}
box(root,0,66,-16,99,12,8,B)
box(g,0,79,18,20,12,16,O);cyl(g,0,29,29,3,145,M,'y');let ret=ring(root,0,0,35,6,5,1,O);ret.material.transparent=true;ret.material.opacity=.42
tag('Virtual center',root,[0,0,29],.2,.73);tag('Guide rollers',root,[47,81,5],.82,.24)
return t=>{let q=.64*sin(tau*t);g.rotation.z=q;stats({'Angle':deg(q),'Guide radius':'79 mm'})}}


function haptic(){
setup(397,0,82,0)
let handle=group(root);ghost.push(cyl(handle,0,6,0,66,8,C,'y'));cyl(handle,0,35,0,13,55,B,'y');cyl(handle,0,62,0,15,6,O,'y')
ring(root,0,0,-24,104,55,12,B).rotation.x=-PI/2
let bottom=root.children.at(-1);bottom.position.set(0,-48,0)
let list=[]
for(let k=0;k<3;k++)for(let side of [-1,1]){
let a=k*tau/3+side*.26,b=k*tau/3+side*.82,base=V(88*cos(a),0,88*sin(a)),tip=V(58*cos(b),0,58*sin(b)),g=group(root,...base.toArray());g.rotation.y=-a
motor(g,0,0,-9*side,13,12).rotation.y=side<0?PI:0;box(g,0,-26,-9*side,17,35,12,B)
let crank=group(g);beam(crank,34,side*5-3,O,6);cyl(crank,0,0,side*2.55,2.5,10.9,M);cyl(crank,34,0,side*7,2.5,8,M)
let foot=ball(crank,[34,0,side*12],5,M);ball(handle,tip.toArray(),5,M)
let stick=rod(root,2.4,K);list.push({tip,g,crank,foot,stick})}
tag('Handle',handle,[0,45,0],.8,.24);tag('Base motor',list[2].g,[0,0,0],.17,.74)
return t=>{let a=t*tau;handle.position.set(7*sin(a),137+5*cos(a),6*sin(2*a));handle.rotation.set(.07*sin(a),.11*cos(a),.08*cos(2*a))
let max=0
for(let {g,tip,crank,foot,stick} of list){let p=handle.localToWorld(tip.clone()),v=g.worldToLocal(p.clone());v.z-=foot.position.z
let q=atan2(v.y,v.x)-Math.acos((v.lengthSq()+34**2-166**2)/(68*hypot(v.x,v.y)))
crank.rotation.z=q;let u=foot.getWorldPosition(V());stick(u.clone().lerp(p,5/166).toArray(),p.clone().lerp(u,5/166).toArray());max=Math.max(max,Math.abs(u.distanceTo(p)-166))}
stats({'Handle height':mm(handle.position.y),'Rod error':max.toFixed(5)+' mm'})}}
function serial(drone){
setup(drone?590:530,drone?45:85,drone?20:121,0)
let base=group(root,0,drone?85:0),g=base,joints=[]
if(drone){
cyl(root,0,130,0,59,32,B,'y')
for(let i=0;i<4;i++){let a=group(root,0,130,0);a.rotation.y=(i+.5)*PI/2;box(a,92,0,0,150,14,13,C);cyl(a,168,14,0,13,30,B,'y');let r=ring(a,168,32,0,75,72,3,M);r.rotation.x=PI/2;r.position.z=0;box(a,168,32,0,138,3,10,K)}
cyl(base,0,-14.5,0,23,29,M,'y');base.rotation.z=PI
}else cyl(base,0,-9,0,46,18,B,'y')
let lens=drone?[28,86,76]:[38,119,104,40,36,30]
for(let i=0;i<lens.length;i++){
let axial=[0,3,5].includes(i),L=lens[i],r=drone?10:16-i
let child=group(g);joints.push(child)
if(axial){let h=i?12:1;motor(g,0,h+5,0,r,10,'y');cyl(child,0,h+12.05,0,r*.8,4,O,'y');let stop=i===5?L:L-5;cyl(child,0,(h+14.05+stop)/2,0,4.5,stop-h-14.05,M,'y');if(i!==5)ring(child,0,L,0,6.9,3.4,9,M);if(i) cyl(g,0,9,0,4,6,M,'y');else cyl(g,0,.5,0,8,1,M,'y')}
else{motor(g,0,0,-14,r,14);cyl(child,0,0,8.1,10,5.8,O);ring(g,0,0,-5.2,6.9,3.4,3.6,M);let link=group(child,0,0,10);link.rotation.z=PI/2;beam(link,L,1,C,8,7);cyl(child,0,0,5.55,3.3,24.9,M)}
g=group(child,0,L,axial?0:14.5)
}
cyl(g,0,5,0,12,10,M,'y');box(g,0,19,0,27,18,21,O)
tag(drone?'Aircraft mount':'Base',base,[0,0,0],.19,drone?.33:.79);tag('Payload',g,[0,19,0],.8,drone?.74:.24)
return t=>{let a=tau*t,vals=drone?[.6*sin(a),.61+.36*cos(a),-.86+.4*sin(a)]:[.48*sin(a),-.22-.3*cos(a),-1.1+.4*cos(a),.68*sin(a),-.55+.38*sin(a),1.6*cos(a)]
joints.forEach((j,i)=>j.rotation[[0,3,5].includes(i)?'y':'z']=vals[i]);let p=g.localToWorld(V(0,19,0));stats({'Horizontal reach':mm(hypot(p.x,p.z)),'Payload Y':mm(p.y)})}}
function adaptive(){
setup(230);let obj=[7,-6];cyl(root,...obj,30,32,27,Y);cyl(root,...obj,6.5,4,20,M);cyl(root,0,0,-8,16,9,B);let jaws=[]
for(let i=0;i<3;i++){
let a=tau*i/3,q=group(root);q.rotation.z=a
box(q,50,0,-8,86,21,9,B);box(q,61,0,0,63,11,7,M)
let f=group(q);box(f,0,0,8.25,19,19,9.5,C);cyl(f,0,0,29,8,32,K);pin(f,0,0,46,3,4)
let d=7*cos(a)-6*sin(a);jaws.push([f,d+Math.sqrt(40**2-85+d*d)])}
tag('Offset gauge',root,[7,-6,45],.23,.25);tag('Independent pad',jaws[0][0],[0,0,43],.79,.76)
return t=>{let x=76-48*wave(t);jaws.forEach(([f,end])=>f.position.x=Math.max(end,x));stats({'Pads touching':jaws.filter(([f,end])=>x<=end).length+' / 3','Gauge Ø':'64 mm'})}}
function jumper(){
setup(410,0,143);box(root,0,-5,0,140,10,85,B)
for(let x of [-42,42])cyl(root,x,146,0,4,292,M,'y')
let g=group(root),foot=group(root);drill(g,0,0,0,106,32,44,"y",[[-42,9.05],[42,9.05],[0,6.2]],C);sleeveY(g,0,-49,0,15,6.15,58,B)
for(let s of [-42,42])sleeveY(g,s,0,0,9,4.1,39,B)
box(foot,0,4,0,44,8,31,K);cyl(foot,0,49,0,6,82,M,'y')
let line=mesh(root,new T.BufferGeometry(),O,0,0,0,false)
let radius=21,N=144,verts=[],faces=[]
for(let i=0;i<=N;i++){for(let j=0;j<6;j++){let b=j*tau/6,a=i*9*tau/N;verts.push((radius+2*cos(b))*cos(a),0,(radius+2*cos(b))*sin(a));let k=i*6+j,n=i*6+(j+1)%6;if(i<N)faces.push(k,k+6,n,k+6,n+6,n)}}
let geo=line.geometry;geo.setIndex(faces);geo.setAttribute('position',new T.Float32BufferAttribute(verts,3));line.material.side=T.DoubleSide;line.frustumCulled=false
cyl(foot,0,9,0,24,3,M,'y');sleeveY(g,0,-18,0,24,15.05,4,M)
tag('Carriage',g,[0,0,0],.19,.26);tag('Linear drive',g,[14,-45,0],.8,.36);tag('Spring',foot,[18,37,0],.82,.72)
let W=Math.sqrt(400/.4),G=9.81,d=.05,eq=G/W**2,u=Math.acos(-eq/(d-eq))/W,v=(d-eq)*W*sin(W*u),fly=2*v/G
return t=>{let s=t*(2*u+fly),f=s>u&&s<u+fly,h=f?v*(s-u)-G*(s-u)**2/2:0,k=f?0:eq+(d-eq)*cos(W*Math.min(s,2*u+fly-s))
g.position.y=146+1000*(h-k);foot.position.y=1000*h;let p=geo.attributes.position
for(let i=0;i<=N;i++)for(let j=0;j<6;j++)p.setY(6*i+j,foot.position.y+10.5+Math.sqrt(3)+i*(115.5-2*Math.sqrt(3)-1000*k)/N+2*sin(j*tau/6))
p.needsUpdate=true;geo.computeVertexNormals()
let vel=f?0:(s<u?1:-1)*W*(d-eq)*sin(W*Math.min(s,2*u+fly-s));stats({'State':f?'Flight':s<u?'Rebound':'Compression','Motor thrust':(2*vel).toFixed(2)+' N','Foot gap':mm(1000*h)})}}
function finger(){
setup(292,39,-46,0);let g=group(root),joints=[]
box(root,-29,0,-7,46,16,6,B);ring(root,0,0,-6.5,7,2.6,5,B)
for(let [i,L] of [55,43,34].entries()){
let joint=group(g);joints.push({joint,pairs:[]});beam(joint,L,i===1?-7:1,C,6,6);pin(joint,0,0,0,2.50,15.2)
for(let s of [-1,1]){
let z=s*14,A=[-13,s*8,z],B1=[13,s*8,z]
for(let [parent,[x,y,z]] of [[g,A],[joint,B1]]){cyl(parent,x,y,z*.42,1.6,11.76,M);box(parent,x,y*.5,0,4,10,10,M);ball(parent,[x,y,z],2,K)}
let cord=rod(root,.85,s>0?O:Y);joints[i].pairs.push({g,A,B1,cord})}
g=group(joint,L,0)}
ball(g,[0,0,0],6,K);tag('Flexor',joints[1].joint,[13,-8,-14],.8,.78);tag('Extensor',joints[0].joint,[13,8,14],.21,.25)
return t=>{let u=wave(t),len=0
joints.forEach(({joint,pairs},i)=>{joint.rotation.z=-[.89*u,1.02*u**1.35,.72*u**1.7][i];for(let {g,A,B1,cord} of pairs){let a=g.localToWorld(V(...A)),b=joint.localToWorld(V(...B1));let t=2.01/a.distanceTo(b);cord(a.clone().lerp(b,t).toArray(),b.clone().lerp(a,t).toArray());if(i===1&&A[1]<0)len=a.distanceTo(b)}})
stats({'PIP flexion':deg(1.02*u**1.35),'PIP take-up':mm(26-len)})}}


function deploy(){
setup(292);let gears=[],sun=gear(root,30,0,O)
cyl(root,0,0,-7,54,7,B);motor(root,0,0,-26,19,32);pin(root,0,0,3,3.94,13)
for(let i=0;i<6;i++){let anchor=group(root);anchor.rotation.z=tau*i/6
let g=group(anchor,48,0),p=gear(g,18,0,M),link=group(g);beam(link,61,14,C);pin(g,0,0,8.5,2.95,24);cyl(link,61,0,21,6,6,O);gears.push({p,link})}
tag('Sun',root,[0,0,9],.18,.26);tag('Folding spoke',gears[0].link,[61,0,21],.83,.7)
return t=>{let a=1.63*(1-wave(t));sun.rotation.z=-a*18/30
gears.forEach(({p,link})=>{p.rotation.z=a+PI/18;link.rotation.z=a});stats({'Arm angle':deg(a),'Tip circle Ø':mm(2*hypot(48+61*cos(a),61*sin(a)))})}}
const builders={E1:gears,E2:()=>belt(false),E3:fixtures,E4:fixtures,E5:linkage,E6:linkage,E7:gears,E8:fixtures,E9:fixtures,M1:()=>planetary(),M2:cycloid,M3:gears,M4:()=>belt(true),M5:diff,M6:linkage,M7:()=>planetary(true),M8:rcm,M9:radial,M10:radial,M11:first,M12:deploy,H1:()=>third(),H2:()=>third(true),H3:fourth,H4:haptic,H5:()=>serial(false),H6:adaptive,H7:()=>serial(true),H8:jumper,X1:finger}
const descriptions={
E1:['Spur pair','A 20-tooth pinion drives a 40-tooth wheel on 60 mm centers.','Verify the signed 2:1 speed ratio. Tooth contact stress needs a load model.'],
E2:['Open belt','Two equal pulleys transfer rotation across 144 mm. The orange mark follows belt travel.','Constant pitch length with 20 mm pitch radii. Smooth belt model assumes no slip. Stock sizes and preload remain open.'],
E3:['Double-supported pin','A leaf rotates on a shaft between two supporting ears.','The shaft axis stays fixed while the tip sweeps an 87 mm arc. Retention and load ratings need a bearing selection.'],
E4:['Keyed sleeve','Two keys carry torque across a pair of 20 mm shafts. Reveal the interior to inspect them.','Equal shaft angles and 20 mm engagement on both sides. Key stress and fit remain open.'],
E5:['Crank–rocker','The 24 mm crank turns continuously. An 82 mm link drives a 64 mm rocker.','Circle intersections close the linkage across a full revolution at 94 mm ground spacing.'],
E6:['Parallelogram','Two 86 mm links keep the 76 mm coupler level through the sweep.','Check both link lengths and zero platform rotation. Joint clearance is idealized.'],
E7:['Matched output gears','Two 24-tooth wheels rock equal arms in opposite directions.','Equal and opposite angular travel about home. Asymmetric load response remains untested.'],
E8:['Quarter-turn hinge','A hinged arm folds between two orange stop blocks.','Stop planes meet the 8 mm leaf at 0° and 90°. No latch or locking action is assumed.'],
E9:['Twin-gusset bracket','The arrow sweeps the applied load at a fixed 141 mm offset. The bracket is shown undeformed.','Static moment is force × 0.141 m. Displacement and failure load require a structural solve.'],
M1:['Compound planetary','Each fixed 54-tooth ring surrounds an 18-tooth sun and three 18-tooth planets. The first carrier drives the second sun.','Both stages satisfy the planetary speed relation. Relative rotation is 16:1. Tooth loading and backlash remain open.'],
M2:['Pin-ring reducer','A 2.4 mm eccentric rolls an eleven-lobe disc past twelve fixed rollers. Six pins take rotation off the disc.','The disc profile follows the roller envelope. The 6.41 mm hole radius includes the 4 mm pin, 2.4 mm orbit and 0.01 mm mesh allowance. A 0.004 mm profile offset compensates for polygon sampling. This is not a print allowance.'],
M3:['Opposed roller jaws','Two meshed arms move roller pads symmetrically about the centerline.','Check the actual pad gap and contact symmetry. No friction or object retention model.'],
M4:['Remote belt joint','The left motor drives the right joint through equal pulleys. The link follows the output shaft.','No-slip ratio 1:1 over 144 mm. Compliance and reversal error require belt data.'],
M5:['Differential rocker','Two independent slides drive a slotted beam. Its center moves with the mean input, and the difference controls tilt.','The linear and angular outputs use different units. Test the gain-scaled map against the task target. This example is nonlinear.'],
M6:['Parallel lift','An offset platform rises on synchronized links. The load stays level and moves sideways during lifting.','Equal links preserve orientation. A vertical-only fixture would require another architecture.'],
M7:['Hypocycloid','A 24-tooth planet rolls inside a fixed 48-tooth ring. A tracer on its pitch circle follows a diameter.','The two transverse components cancel. The tracer is an unloaded measurement point.'],
M8:['Guided arc','Two opposed roller pairs locate a circular sector. The shaft centerline passes through the same remote point at every angle.','The orange reticle is a virtual datum. The input is sector rotation. Traction and guide preload are unmodeled.'],
M9:['Crank-driven squeeze','Two cranks drive equal connecting rods. Near closure, less gap change per input angle raises ideal gripping force.','The drive stops short of dead center. Force through a finite compression stroke still needs a load case.'],
M10:['Three radial jaws','A common plate drives three identical radial sliders spaced 120° apart.','The inscribed circle remains centered for ideal symmetric motion. Off-center capture requires free-object contact tests.'],
M11:['Crank and slotted rocker','A roller follows a rounded track. Crossed slides keep the pickup upright while the shaft turns once.','160 mm transfer with 20 mm obstacle clearance. The part resets between cycles.'],
M12:['Synchronized deployment','A central gear drives six pinions with equal phase offsets. Each pinion unfolds one spoke.','Compare all six tip radii throughout deployment. Stowed size includes the arm width and gear housing.'],
H1:['Nested gimbal','One motor rides on the outer cradle. The two axes intersect at the virtual tool pivot.','Rigid rotation preserves the pivot. Model housings represent ideal motors without a verified torque rating.'],
H2:['Three-axis gimbal','A base turntable adds roll to two nested axes. Tilt moves the tool around their shared center.','The shown path stays away from gimbal lock. Torque, cabling and full orientation coverage need separate tests.'],
H3:['Delta with yaw','Three base drives move a platform through six rods. A fourth motor rotates the payload.','The illustrated variant includes yaw. Each 400 mm rod closes against a 170 mm upper arm. Speed and tracking remain untested.'],
H4:['Rotary parallel handle','Six grounded drives actuate the handle through fixed-length rods. Drag to see how each rod moves.','Inverse kinematics solves each 34 mm crank against a 166 mm rod. Inertia and haptic transparency require dynamics.'],
H5:['Six-axis serial arm','Three positioning joints and three wrist joints carry a payload on a prescribed path.','Rigid chain with ideal shaft inputs. A baseline for comparison, with no claim of optimal inertia or rated payload.'],
H6:['Independent pad closure','Three driven pads stop independently on a laterally offset round gauge.','Geometric first contact only. The fixture holds the gauge. It cannot establish free-object grasp success.'],
H7:['Underslung arm','A yaw joint and two pitch joints place a payload below a fixed quadrotor frame.','Prescribed joint motion in the aircraft frame. No flight or thrust model. Arm-induced body motion is unverified.'],
H8:['Guided spring hopper','A 400 g carriage compresses a 400 N/m spring by 50 mm. The spring unloads before ballistic flight.','The ideal linear motor offsets viscous drag (2 N·s/m) during stance. The model assumes a massless foot and lossless touchdown. Initial spring energy is 0.5 J.'],
X1:['Antagonistic finger','Three planar joints use paired local tendons. Each span connects two moving eyelets.','Six variable free spans with ideal take-up at the guides. Remote spools, routing beyond the guides, preload and friction are unresolved.']
}

function reset(a=.5,e=.26){az=a;el=e;zoom=1}
function cutaway(){for(let obj of ghost){let g=obj.isGroup?obj.children[0]:obj;g.material.transparent=see;g.material.opacity=see?.13:1;g.material.depthWrite=!see;g.material.needsUpdate=true}$('#cut').classList.toggle('on',see)}
let w,h,aspect,revs=0
function draw(){
let W=view.clientWidth,H=view.clientHeight;if(w!==W||h!==H){w=W;h=H;renderer.setSize(w,h)}
let range=span/zoom*Math.max(1,aspect*w/h)
cam.right=range/2;cam.left=-cam.right;cam.top=range*h/w/2;cam.bottom=-cam.top;cam.updateProjectionMatrix()
cam.position.copy(center).add(V(sin(az)*cos(el),sin(el),cos(az)*cos(el)).multiplyScalar(1400));cam.lookAt(center)
step(t+(['M1','M2','E2'].includes(tasks[index].id)?revs:0));renderer.render(scene,cam);$('#scrub').value=t*1000;$('#percent').textContent=Math.round(t*100)+'%'
if(ann)labels.forEach(({name,g,p,x,y},i)=>{let a=g.localToWorld(V(...p)).project(cam),u=(1+a.x)*w/2,v=(1-a.y)*h/2,b=name.length*7+18,X=Math.max(b/2+3,Math.min(w-b/2-3,x*w)),Y=Math.max(65,h*y)
let [l,c,r,s]=$('#labels').children[i].children
for(let [m,o] of [[l,{x1:X,y1:Y,x2:u,y2:v}],[c,{cx:u,cy:v}],[r,{x:X-b/2,y:Y-12,width:b}],[s,{x:X,y:Y+4}]])for(let k in o)m.setAttribute(k,o[k])})}
let canvas=renderer.domElement,drag
canvas.style.touchAction='none'
canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)}
canvas.onpointermove=e=>{if(!drag)return;az-=(e.clientX-drag[0])*.009;el=Math.min(1.55,Math.max(-1.55,el+(e.clientY-drag[1])*.009));drag=[e.clientX,e.clientY];draw()}
canvas.onlostpointercapture=()=>drag=null
canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.6,Math.min(4,zoom*Math.exp(-e.deltaY*.0015)));draw()}
$('#home').onclick=()=>{reset();draw()};$('#front').onclick=()=>{reset(0,0);draw()};$('#back').onclick=()=>{reset(PI+.25,.15);draw()}
$('#cut').onclick=()=>{see=!see;cutaway();draw()};$('#anno').onclick=()=>{ann=!ann;$('#labels').style.display=ann?'':'none';$('#anno').classList.toggle('on',ann);draw()}
function play(v){playing=v;$('#play').textContent=v?'Pause':'Play'}
$('#play').onclick=()=>play(!playing);$('#scrub').oninput=e=>{play(false);t=e.target.value/1000;draw()};$('#speed').onclick=()=>{rate=rate===1?.25:rate===.25?.5:1;$('#speed').textContent=rate+'×'}

const tasks=await (await fetch('./tasks.json')).json(),proof=await(await fetch('./checks.json')).json()
const levels={E:'Easy',M:'Medium',H:'Hard',X:'Extra hard'},tools={G:'FreeCAD / OCCT · geometry',K:'SciPy · kinematics',L:'SciPy · equilibrium',D:'Pinocchio · dynamics',F:'Gmsh + CalculiX · structure',C:'MuJoCo · contact'}
function choose(i){
if(root){scene.remove(root);root.traverse(m=>{m.geometry?.dispose();m.material?.dispose()})}
revs=0;index=(i+tasks.length)%tasks.length
let item=tasks[index],id=item.id,[name,goal,scope]=descriptions[id]
labels=[];ghost=[];root=group(scene);step=builders[id](id)
reset(.43,.28);aspect=({M11:1.04,M9:1.04,M10:1.04,H3:1.02,E2:.66,E4:.67,H4:.86,H5:1.04,H8:1.12})[id]||.96
t=id==='M11'?.12:.17
$('#code').textContent=id+'   /   '+levels[id[0]].toUpperCase()+'   ·   '+String(index+1).padStart(2,'0')+' / 30'
$('#task').textContent=item.name
$('h1').textContent=name;$('#goal').textContent=goal
$('#select').value=id;history.replaceState(null,'','#'+id)
$('#evaluation').innerHTML=[['Function','30',item.fixture_and_function],['Constraints','40',item.additional_constraints],['Objectives','30',item.objectives]].map(([k,n,v])=>'<div class=paper><span>'+n+' pts</span><small>'+k.toUpperCase()+'</small><p>'+v+'</p></div>').join('')
$('#tools').textContent=item.tools.map(k=>tools[k]).join('   /   ')+'  •  '+({A:'Analytical checks',B:'Validated models needed',C:'Physical calibration needed'})[item.risk]
$('#fault').textContent='Reject or flag — '+item.negative_test
document.querySelectorAll('nav button').forEach((m,j)=>m.classList.toggle('on',index===j))
$('#labels').innerHTML=labels.map(({name})=>'<g><line stroke="#50676d" stroke-width="1.3"/><circle r="4" fill="#efa12e" stroke="#223840"/><rect height="23" rx="5" fill="#102f39"/><text font-family="system-ui" font-size="12" text-anchor="middle" font-weight="550" fill="white">'+name+'</text></g>').join('')
$('#cut').hidden=!ghost.length;see=id==='M11';cutaway();draw()
check('Model assumptions',scope);$('#proof').textContent=(proof[id]||'')+(['E1','E7','M1','M3','M7','M12'].includes(id)?' Tooth vertices screened at 91 mesh phases.':id==='M2'?' Minimum sampled roller gap ≈ 0.001 mm.':'')
$('#proof').textContent+=' Mesh screen · 73 poses.'
let target=({M11:'150 g · 160 mm transfer · 25 mm vertical approach · ≤2° tilt · 60 mm barrier · one turn',H1:'500 g at 100 mm · ±40° and ±35° · ≤2 mm drift · 1 N·m and 180°/s per axis',H3:'300 g · 300 × 300 × 120 mm · ±90° yaw · ≤1° tilt · ≤2 mm loaded error',M1:'16:1 · Ø70 × 50 mm maximum · 1.91 N·m survival torque · mass / diameter / height weights 20 / 40 / 40. The enlarged example shows the transmission only.'})[id]
$('#targets').hidden=!target;$('#targets').textContent=target?'Earlier proposed targets · '+target:''
}
tasks.forEach(({id,name},i)=>{if(id.slice(1)==='1')$('nav').insertAdjacentHTML('beforeend','<h3>'+levels[id[0]]+'</h3>')
let b=document.createElement('button');b.innerHTML='<small>'+id+'</small>'+name;b.onclick=()=>{choose(i);if(window.scrollY>75)window.scrollTo(0,0)};$('nav').append(b);$('#select').add(new Option(id+' · '+name,id))})
$('#select').onchange=e=>choose(tasks.findIndex(x=>x.id===e.target.value))
$('#filter').oninput=e=>{let v=e.target.value.trim().toLowerCase();document.querySelectorAll('nav button').forEach((b,i)=>b.style.display=[tasks[i].id,tasks[i].name,...descriptions[tasks[i].id].slice(0,1)].join(' ').toLowerCase().includes(v)?'flex':'none')
document.querySelectorAll('nav h3').forEach(h=>{let n=h.nextElementSibling;while(n&&n.tagName==='BUTTON'&&n.style.display==='none')n=n.nextElementSibling;h.hidden=!n||n.tagName==='H3'})}
function jump(d){$('#filter').value='';$('#filter').oninput({target:$('#filter')});choose(index+d);$('nav .on').scrollIntoView({block:'nearest'})}
$('#prev').onclick=()=>jump(-1);$('#next').onclick=()=>jump(1)
function route(){let j=tasks.findIndex(x=>x.id===location.hash.slice(1));choose(j<0?9:j);let item=$('nav .on');$('nav').scrollTop=item.offsetTop-$('nav').offsetTop-80}
onhashchange=route;route();new ResizeObserver(draw).observe(view)
let last=0;function loop(now){if(playing&&now-last>30){t+=Math.min(110,now-last)*rate/10000;if(t>=1){revs++;t-=1}draw();last=now}if(!playing)last=now;requestAnimationFrame(loop)}requestAnimationFrame(loop)

