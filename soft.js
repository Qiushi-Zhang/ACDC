import * as T from './three.module.min.js'
export function fallback(){
const cv=document.createElement('canvas'),ctx=cv.getContext('2d')
let width,height,depth,img,px
function size(w,h){
width=cv.width=Math.round(w*1.25);height=cv.height=Math.round(h*1.25);cv.style.width=w+'px';cv.style.height=h+'px';img=ctx.createImageData(width,height);depth=new Float32Array(width*height);px=new Uint32Array(img.data.buffer)}
function render(scene,cam){
scene.updateMatrixWorld();cam.updateMatrixWorld();depth.fill(-Infinity);px.fill(0)
let vp=new T.Matrix4().multiplyMatrices(cam.projectionMatrix,cam.matrixWorldInverse)
let list=[];scene.traverse(o=>{if(o.isMesh)list.push(o)})
for(let o of list.sort((a,b)=>a.material.opacity<b.material.opacity?1:-1)){
let m=new T.Matrix4().multiplyMatrices(vp,o.matrixWorld).elements
let g=o.geometry,v=g.attributes.position.array,id=g.index?.array,c=o.material.color.clone().convertLinearToSRGB(),trans=o.material.opacity<1
let u=o.userData.buf??=new Float32Array(v.length)
for(let i=0;i<v.length;i+=3){
let x=v[i],y=v[i+1],z=v[i+2];u[i]=(1+x*m[0]+y*m[4]+z*m[8]+m[12])*width/2;u[i+1]=(1-x*m[1]-y*m[5]-z*m[9]-m[13])*height/2;u[i+2]=-(x*m[2]+y*m[6]+z*m[10]+m[14])*2500*width*cam.projectionMatrix.elements[0]/2}
for(let i=0;i<(id?id.length:v.length/3);i+=3){
let a=(id?id[i]:i)*3,b=(id?id[i+1]:i+1)*3,d=(id?id[i+2]:i+2)*3
let x=u[a],y=u[a+1],z=u[a+2],p=u[b]-x,q=u[b+1]-y,r=u[b+2]-z,s=u[d]-x,t=u[d+1]-y,j=u[d+2]-z,det=p*t-q*s
if(det>=-.0001)continue
let X=Math.max(0,Math.ceil(x+Math.min(0,p,s))),Y=Math.max(0,Math.ceil(y+Math.min(0,q,t))),xx=Math.min(width-1,Math.floor(x+Math.max(0,p,s))),yy=Math.min(height-1,Math.floor(y+Math.max(0,q,t)))
let nx=r*t-q*j,ny=p*j-s*r,nz=-det,len=Math.sqrt(nx*nx+ny*ny+nz*nz),light=(nx*.35-ny*.75+nz*.56)/len,k=255*(.65+.49*Math.max(0,light)),f=42*Math.max(0,light)**12
let color=0xff000000|Math.min(255,c.r*k+f)|Math.min(255,c.g*k+f)<<8|Math.min(255,c.b*k+f)<<16
for(let h=Y;h<=yy;h++){
let A=(X-x)*t-(h-y)*s,B=p*(h-y)-q*(X-x)
for(let w=X,n=h*width+X;w<=xx;w++,n++,A+=t,B-=q){
if(A>.001||B>.001||A+B<det-.001)continue
let Z=z+(A*r+B*j)/det
if(Z<=depth[n])continue
if(trans){if(((w+h)%5)!==0)continue}
depth[n]=Z;px[n]=color}}}}
for(let i=width+1;i<px.length;i++)if(px[i]&&(depth[i]-depth[i-1]>3||depth[i]-depth[i-width]>3))px[i]=0xff000000|((px[i]&0xfefefe)>>1)
ctx.putImageData(img,0,0)}
return {domElement:cv,setPixelRatio(){},setSize:size,render}}
