import {transfer,spacing,delta} from './kin.mjs'
let e=0,f=0,l=0,n=0,min=1e5,max=0,gap=1e4,err=0;
for(let j=0;j<=3600;j++){let {cx,cy,q,x,y}=transfer(j/3600),{p,h}=spacing(j/3600)
e=Math.max(e,Math.abs(x*Math.cos(q)-(y+70)*Math.sin(q)),Math.abs(cx*Math.cos(q)-(cy+70)*Math.sin(q)))
f=Math.max(f,Math.abs(Math.hypot(p,2*h)-70));let a=Math.hypot(cx,cy+70),b=Math.hypot(x,y+70);min=Math.min(min,a,b);max=Math.max(max,a,b);gap=Math.min(gap,b-a)
err=Math.max(err,Math.abs(y<=64?Math.abs(x)-80:Math.abs(x)<=64?y-80:Math.hypot(Math.abs(x)-64,y-64)-16))}
for(let x=-150;x<=150;x+=10)for(let y=300;y<=420;y+=10)for(let z=-150;z<=150;z+=10){n++;for(let {pair} of delta(x,y,z))for(let j of [-22,22]){let [a,b,c]=pair(j);l=Math.max(l,Math.abs(Math.hypot(...c.map((v,i)=>v-b[i]))-400))}}
console.log({e,f,l,n,min,max,gap,err})
if(!(Math.max(e,f,l,err)<1e-6&&min>=14&&max<=169&&gap>10))throw Error('link closure')
let count=0,rr=0,drift=0
for(let i=-40;i<=40;i++)for(let j=-35;j<=35;j++){
let a=i*Math.PI/180,b=j*Math.PI/180
let frame=(x,y,z)=>[x*Math.cos(b)-y*Math.sin(b),(x*Math.sin(b)+y*Math.cos(b))*Math.cos(a)-z*Math.sin(a),(x*Math.sin(b)+y*Math.cos(b))*Math.sin(a)+z*Math.cos(a)]
let p=frame(0,100,0),axis=frame(0,1,0)
drift=Math.max(drift,Math.hypot(...p.map((x,i)=>x-100*axis[i])))
count++
for(let k=0;k<360;k+=5){let u=k*Math.PI/180;for(let y of [42,48]){let [x,_,z]=frame(19*Math.cos(u),y,19*Math.sin(u));rr=Math.max(rr,Math.hypot(x,z))}}}
console.log({count,rr,drift});if(!(rr<60&&drift<1e-6))throw Error('pivot')
