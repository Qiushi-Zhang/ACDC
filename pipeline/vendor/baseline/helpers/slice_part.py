"""Pinned automatic Bambu orient/arrange/slice; no human orientation changes."""
import argparse,os,json,subprocess,time,zipfile,re,hashlib
from pathlib import Path

def summarize_gcode(text):
    role='';absolute=True;last_e=0.;support_e=0.;support_moves=0;extrusion=0.
    for line in text.splitlines():
        if line.startswith('; FEATURE:') or line.startswith(';TYPE:'):role=line.split(':',1)[1].strip()
        cmd=line.split(';')[0].strip()
        if cmd=='M83':absolute=False
        elif cmd=='M82':absolute=True
        m=re.search(r'\bE(-?(?:\d+(?:\.\d*)?|\.\d+))',cmd)
        if cmd.startswith('G92') and m:last_e=float(m[1])
        elif re.match(r'^G[0123]\s',cmd) and m:
            e=float(m[1]);de=e-last_e if absolute else e;last_e=e if absolute else last_e+e
            if de>0 and re.search(r'\b[XY]-?\d',cmd):
                extrusion+=de
                if 'support' in role.lower() or 'raft' in role.lower():support_e+=de;support_moves+=1
    return dict(support_extrusion_filament_mm=support_e,support_extruding_moves=support_moves,total_extrusion_filament_mm=extrusion)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('stl');ap.add_argument('output');a=ap.parse_args()
    root=Path(os.environ.get('BAMBU_ROOT','/opt/bambu'));out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=True)
    src=Path(a.stl).resolve();env=dict(os.environ,LC_ALL='C',DISPLAY=':91',XDG_SESSION_TYPE='x11',GDK_BACKEND='x11',LIBGL_ALWAYS_SOFTWARE='1',OMP_NUM_THREADS='1');env.pop('WAYLAND_DISPLAY',None)
    lib=root/'xvfb/root/usr/lib/x86_64-linux-gnu';env['LD_LIBRARY_PATH']=str(root/'squashfs-root/bin')+':'+str(lib)
    xlog=(out/'xvfb.log').open('w');x=subprocess.Popen([str(root/'xvfb/root/usr/bin/Xvfb'),':91','-screen','0','1024x768x24','-nolisten','tcp','-ac'],env={**env,'LD_LIBRARY_PATH':str(lib)},stdout=xlog,stderr=xlog)
    try:
        time.sleep(.5)
        profiles=root/'profiles'
        cmd=[str(root/'squashfs-root/bin/bambu-studio'),'--debug','2','--datadir',str(out/'slicer-config'),'--load-settings',str(profiles/'machine.json')+';'+str(profiles/'process.json'),'--load-filaments',str(profiles/'filament.json'),'--orient','1','--arrange','1','--slice','0','--export-settings',str(out/'effective-settings.json'),'--outputdir',str(out),'--export-3mf','sliced.3mf',str(src)]
        (out/'command.json').write_text(json.dumps(cmd,indent=2));started=time.monotonic()
        with (out/'slicer.log').open('w') as log:p=subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=90)
        result={'returncode':p.returncode,'elapsed_seconds':time.monotonic()-started,'input_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'profile_sha256':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in profiles.glob('*.json')},'slicer_version':'02.09.01.70','automatic_orientation':True,'automatic_arrangement':True,'gcode':{}}
        artifact=out/'sliced.3mf'
        if p.returncode==0 and artifact.exists():
            with zipfile.ZipFile(artifact) as z:
                for n in z.namelist():
                    if n.endswith('.gcode'):result['gcode'][n]=summarize_gcode(z.read(n).decode(errors='replace'))
            result['slicing_succeeded']=bool(result['gcode']) and all(v['total_extrusion_filament_mm']>0 for v in result['gcode'].values())
        else:result['slicing_succeeded']=False
        result['zero_generated_support']=result['slicing_succeeded'] and all(v['support_extruding_moves']==0 for v in result['gcode'].values())
        (out/'slice_summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
        if not result['slicing_succeeded']:raise SystemExit(1)
    finally:
        if x.poll() is None:x.terminate();x.wait(timeout=5)
        xlog.close()
if __name__=='__main__':main()
