const {sin,cos,atan2,hypot,sqrt,PI,acos}=Math
export function transfer(t){
const a=t*2*PI, R=76*80/hypot(80,70),cx=R*cos(a),cy=6+R*sin(a),q=atan2(cx,cy+70),s=Math.abs(q),u=Math.tan(s)
let x,y
if(u>=80/134){x=80;y=80/u-70}
else if(u<=64/150){x=150*u;y=80}
else{let d=64*sin(s)+134*cos(s),l=d+sqrt(d*d-64**2-134**2+16**2);x=l*sin(s);y=l*cos(s)-70}
return {cx,cy,q,x:x*Math.sign(q),y,a}}
export function spacing(t){let p=42.5-17.5*cos(t*2*PI);return {p,h:sqrt(70**2-p*p)/2}}
export function wrist(t){return [40*sin(t*2*PI),35*cos(t*4*PI)]}
export function delta(x,y,z){return [0,1,2].map(i=>{
let a=i*PI*2/3+PI/6,c=cos(a),s=sin(a),d=x*c+z*s-93,h=x*s-z*c,r=hypot(d,y),b=atan2(y,d)-acos((r*r+h*h+170**2-400**2)/(340*r))
let pair=j=>[[139*c-j*s,0,139*s+j*c],[(139+170*cos(b))*c-j*s,-170*sin(b),(139+170*cos(b))*s+j*c],[x+46*c-j*s,-y,z+46*s+j*c]]
return {b,c,s,pair}})}
export function path(t){let a=2*PI*t;return [-138*cos(a),406-98*sin(a)**2,88*cos(a),-PI/2*cos(a)]}
