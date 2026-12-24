'use strict';
const one = s => document.querySelector(s);
const video = one('video'), play = one('#play'), slider = one('#seek');
const views = [...document.querySelectorAll('[data-camera]')];
const paths = [...document.querySelectorAll('[data-path]')];
const rates = [...document.querySelectorAll('[data-rate]')];
const fullscreen = one('#expand');
const motions = {
  line: {cycle:.74260988712,duration:3,frames:180,labels:['Pick','70 mm','Place'],description:'70 mm linear transfer with 12 mm lift'},
  circle: {cycle:.6,duration:2.4,frames:120,labels:['','70 mm diameter',''],description:'A horizontal circle with a 70 mm diameter'},
  spiral: {cycle:2.4,duration:9.6,frames:384,labels:['','36 mm rise',''],description:'Two turns up and two turns down over a height of 36 mm'}
};
let motion='line', {cycle,duration,frames}=motions.line;
const lift = 0.07730174543, transit = 0.18670145270;
let running = !matchMedia('(prefers-reduced-motion: reduce)').matches;
let rate = .25, progress = 0, camera = -1, loading = true, generation = 0;
const clips = new Map();
const start = [0, lift, lift+transit, lift*2+transit, cycle/2, cycle/2+lift, cycle/2+lift+transit, cycle-.03, cycle];
const phases = ['Lift','Transfer','Lower','Release','Retract','Return','Descend','Pick up'];
let lastFrame = -1, direction = '', sites=[], loadingTimer;
function highlight(name) {
  if (direction===name) return;
  direction=name;
  paths.forEach(b=>b.setAttribute('aria-pressed',b.dataset.path===name));
}
function diagram() {
  const line=motion==='line';
  one('.path').setAttribute('aria-label',motions[motion].description);
  video.setAttribute('aria-label',motions[motion].description);
  one('.trace').setAttribute('viewBox',line?'0 0 216 65':'0 0 216 110');
  one('#stations').style.display=line?'':'none';
  [...one('.endpoints').children].forEach((el,i)=>el.textContent=motions[motion].labels[i]);
  sites=Array.from({length:frames+1},(_,k)=>{
    const t=2*Math.PI*k/frames;
    const spiral=motion==='spiral', angle=t*(spiral?4:1);
    const r=spiral?25+10*Math.cos(t):35;
    const x=-r*Math.cos(angle), y=-r*Math.sin(angle), z=-18*Math.cos(t);
    const point=spiral?[108+2.32*x,50-2.02*z-.42*y]:[108+1.35*x,55-1.35*y];
    return point.map(a=>a.toFixed(2));
  });
  one('#guide').setAttribute('d',line?'M14 49V17H200V49':'M'+sites.join('L'));
}
function linePosition(time) {
  const step = start.findIndex(t => t > time)-1;
  const u = (time-start[step])/(start[step+1]-start[step]);
  const eased = u**3*(10-15*u+6*u*u);
  const p = [step<4?14:200, step<4?200:14];
  const route = [[p[0],49],[p[0],17],[p[1],17],[p[1],49],[p[1],49]];
  const leg = step%4;
  const pos = route[leg].map((x,i) => x+(route[leg+1][i]-x)*eased);
  return [phases[step],pos,route.slice(0,leg+1).concat([pos])];
}
function paint(fraction) {
  progress = Math.max(0, Math.min(1, fraction));
  const frame = Math.min(frames-1, Math.floor(progress*frames+1e-5));
  if (lastFrame === frame) return;
  lastFrame = frame;
  const time = frame/frames*cycle;
  const down=motion==='spiral' && frame>=frames/2;
  highlight(motion==='spiral'?(down?'down':'up'):motion);
  const [phase,pos,trail]=motion==='line'?linePosition(time):[
    motion==='circle'?'Circle':down?'Spiral down':'Spiral up',sites[frame],
    sites.slice(down?frames/2:0,frame+1)
  ];
  one('#point').setAttribute('cx',pos[0]);
  one('#point').setAttribute('cy',pos[1]);
  one('#trail').setAttribute('d','M'+trail.join('L'));
  one('#phase').textContent = phase;
  one('#now').textContent = time.toFixed(3);
  slider.value = frame;
  slider.setAttribute('aria-valuetext',phase+', '+Math.round(time*1000)+' milliseconds');
  one('.timeline').style.setProperty('--pos',(frame/(frames-1)*100)+'%');
}
function button() {
  play.classList.toggle('paused',!running);
  play.title = running ? 'Pause' : 'Play';
  play.setAttribute('aria-label',play.title);
}
function speed() {
  video.playbackRate = duration / cycle * rate;
  rates.forEach(b => b.setAttribute('aria-pressed',+b.dataset.rate===rate));
}
function playback(on) {
  running = on;
  button();
  if (!on || loading) {video.pause();return;}
  const id = generation;
  speed();
  video.play().catch(() => {
    if (generation===id && video.paused) {running=false;button();}
  });
}
function jump(frame) {
  paint(Math.min(Math.max(frame,0),frames-1)/frames);
  if (!loading) video.currentTime = progress*duration + .00001;
}
function ready() {
  if (!loading || !video.readyState) return;
  loading = false;
  clearTimeout(loadingTimer);
  one('.load').hidden=true;
  jump(lastFrame);
  playback(running);
}
// Each short loop is seekable even when the host doesn't support byte ranges.
async function clip(file) {
  const response = await fetch(file);
  if (!response.ok) throw new Error('Clip unavailable');
  return URL.createObjectURL(new Blob([await response.arrayBuffer()],{type:'video/mp4'}));
}
async function changeView(i,choice=null) {
  const target = choice===null?motion:['up','down'].includes(choice)?'spiral':choice;
  const first = choice==='down'?motions.spiral.frames/2:0;
  if (i===camera && target===motion && one('#error').hidden) {
    if (choice!==null) jump(first);
    return;
  }
  const id = ++generation;
  camera = i;
  loading = true;
  video.pause();
  clearTimeout(loadingTimer);
  loadingTimer=setTimeout(()=>{one('.load').hidden=false;},380);
  if (choice!==null) {
    motion=target;
    ({cycle,frames,duration}=motions[motion]);
    slider.max=frames-1;
    one('#total').textContent=cycle.toFixed(3)+' s';
    lastFrame=-1;
    diagram();
    jump(first);
  }
  views.forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
  const name = views[i].dataset.camera;
  const file = (motion==='line'?'':motion+'-')+name+'.mp4';
  one('#error').hidden = true;
  one('#error a').href = file;
  if (!clips.has(file)) clips.set(file,clip(file).catch(()=>file));
  const source = await clips.get(file);
  if (id!==generation) return;
  video.poster = name+'.webp';
  video.src = source;
  video.load();
}
function failed(){
  if (video.src.startsWith('blob:')) {
    video.src = one('#error a').href;
    video.load();
    return;
  }
  playback(false);
  clearTimeout(loadingTimer);
  one('.load').hidden=true;
  one('#error').hidden = false;
}
video.muted = true;
video.addEventListener('loadedmetadata',ready);
video.addEventListener('error',failed);
video.addEventListener('pause',()=>{
  if (running && video.paused && !loading && !video.ended) {running=false;button();}
});
video.addEventListener('playing',()=>{running=true;button();});
if ('requestVideoFrameCallback' in video) {
  function next(_,meta) {
    if (running && !loading && !video.seeking) paint(meta.mediaTime/duration);
    video.requestVideoFrameCallback(next);
  }
  video.requestVideoFrameCallback(next);
} else {
  function next() {
    if (running && !loading && !video.seeking) paint(video.currentTime/duration);
    requestAnimationFrame(next);
  }
  requestAnimationFrame(next);
}
play.onclick = () => playback(!running);
one('#restart').onclick = () => {jump(0);playback(true);};
slider.oninput = () => {playback(false); jump(+slider.value);};
views.forEach((b,i) => b.onclick = () => changeView(i));
paths.forEach(b => b.onclick = () => changeView(camera,b.dataset.path));
rates.forEach(b => b.onclick = () => {rate=+b.dataset.rate;speed();});
if (document.fullscreenEnabled) {
  fullscreen.hidden = false;
  fullscreen.onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch { fullscreen.hidden=true; }
  };
  document.addEventListener('fullscreenchange',()=>{
    const full = !!document.fullscreenElement;
    fullscreen.classList.toggle('active',full);
    fullscreen.title = full?'Exit fullscreen':'Enter fullscreen';
    fullscreen.setAttribute('aria-label',fullscreen.title);
  });
}
document.addEventListener('keydown',e=>{
  if (e.altKey || e.ctrlKey || e.metaKey || e.target===slider) return;
  if (e.code==='Space' && !e.target.closest('button,a')) {e.preventDefault(); playback(!running);}
  if (e.key==='ArrowLeft'||e.key==='ArrowRight') {
    e.preventDefault();
    playback(false);
    jump(+slider.value+(e.key==='ArrowLeft'?-1:1));
  }
});
button();
changeView(0,'line');
