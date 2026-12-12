"""Shared deterministic IO; no model calls or designer-code execution."""
import hashlib, json, os, subprocess, time, signal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SETTINGS = json.loads((ROOT/'settings.json').read_text())
DENSITIES = {'PLA': .00124, 'steel': .00785, 'aluminum': .0027, 'brass': .0085}
WEIGHTS = {'FR-02':9,'FR-03':9,'FR-04':9,'HC-02':6.2,'HC-03':6.2,'HC-04':6.2,'HC-05':6.2,'HC-06':6.2,'AS-01':10,'MF-01':10,'SO-MASS':4,'SO-DIAMETER':4,'SO-HEIGHT':4,'SO-INERTIA':10,'RS-01':0,'SRC-01':0,'FIT-01':0}
def read(p): return json.loads(Path(p).read_text())
def write(p, value):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_suffix(p.suffix+'.tmp');temp.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n');temp.replace(p)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def finding(passed, reason, demonstrated=False, **evidence):
    return dict(status='PASS' if passed else 'FAIL', finding_code='verified_pass' if passed else 'demonstrated_failure' if demonstrated else 'missing_evidence', reason=reason, **evidence)
def command(argv, output, timeout=600, cad=False, extra_env=None):
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',FEM_RUNTIME=SETTINGS['freecad'],BAMBU_ROOT=SETTINGS['bambu'])
    home=output.parent/'runtime_home';home.mkdir(exist_ok=True)
    env.update(XDG_CACHE_HOME=str(home/'cache'),XDG_CONFIG_HOME=str(home/'config'),QT_QPA_PLATFORM='offscreen')
    env['PYTHONPATH']=(SETTINGS['freecad']+'/usr/lib' if cad else '/home/qiushi/Documents/Codex/2026-11-02/alr/work/cadlibs')+':'+str(ROOT)+':'+str(ROOT/'helpers')
    if extra_env:env.update(extra_env)
    if cad:argv=[SETTINGS['freecad']+'/AppRun','python',*map(str,argv)]
    else:argv=['/usr/bin/python3',*map(str,argv)]
    start=time.monotonic()
    with output.open('w') as f:
        p=subprocess.Popen(argv,env=env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        try:p.wait(timeout=timeout)
        except BaseException:
            if p.poll() is None:os.killpg(p.pid,signal.SIGKILL)
            p.wait();raise
    result=dict(argv=argv,returncode=p.returncode,elapsed_seconds=time.monotonic()-start,log=str(output))
    write(output.with_suffix('.command.json'),result)
    if p.returncode:raise RuntimeError(f'Process exit {p.returncode}: {output}')
    return result
