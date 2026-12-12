"""Bind configurable dependency locations to the frozen evaluator's ABI paths."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from .config import ROOT, read
from .release import SOURCE, BASELINE, verify

CANONICAL = {
    'freecad': '/home/qiushi/Desktop/kimi test/.runtime/squashfs-root',
    'cadlibs': '/home/qiushi/Documents/Codex/2026-11-02/alr/work/cadlibs',
    'bambu': '/home/qiushi/Documents/Codex/2026-11-01/can-x20/outputs/original-gpt-D0-D2-reevaluation/runtime',
    'baseline': '/home/qiushi/Documents/Codex/2026-11-01/can-x20/hybrid_eval/releases/v1_3_28',
}

def load(path):
    c = read(path)
    if set(c) != {'freecad', 'cadlibs', 'bambu'}:
        raise ValueError('Runtime needs freecad, cadlibs and bambu paths only')
    for k in c:
        c[k] = str(Path(c[k]).expanduser().resolve())
        if not Path(c[k]).is_dir():
            raise ValueError('Missing runtime directory: ' + k)
    if not Path(c['freecad'], 'AppRun').is_file():
        raise ValueError('FreeCAD AppRun missing')
    return c

def command(runtime, writable, args):
    """New mount namespace only; no modification of historical host paths."""
    c = ['bwrap', '--die-with-parent', '--new-session', '--unshare-user',
         '--unshare-pid', '--ro-bind', '/', '/', '--dev-bind', '/dev', '/dev',
         '--proc', '/proc', '--tmpfs', '/tmp', '--clearenv']
    for path in sorted({str(Path(p).resolve()) for p in writable}):
        c += ['--bind', path, path]
    bindings = dict(runtime, baseline=str(BASELINE))
    for k, target in CANONICAL.items():
        c += ['--ro-bind', bindings[k], target]
    c += ['--setenv', 'PATH', '/usr/bin:/bin', '--setenv', 'PYTHONDONTWRITEBYTECODE', '1',
          '--setenv', 'OPENBLAS_NUM_THREADS', '1', '--setenv', 'OMP_NUM_THREADS', '1',
          '--setenv', 'QT_QPA_PLATFORM', 'offscreen', '--setenv', 'PYTHONPATH',
          CANONICAL['cadlibs'] + ':' + str(Path(__file__).resolve().parents[1]), '--chdir', str(ROOT)]
    return c + list(map(str, args))

def verify_numerical(runtime):
    """Check every FEM pin inside the same effective mount namespace."""
    fem = SOURCE/'evaluator/fem'
    cmd = command(runtime, [], ['/usr/bin/python3', fem/'runtime_identity.py', fem/'runtime_binding.json'])
    cmd.insert(1, '--unshare-net')
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if p.returncode:
        raise RuntimeError('Numerical runtime preflight failed: ' + p.stderr[-2000:])
    result = json.loads(p.stdout)
    if result.get('status') != 'PASS' or result.get('files', 0) <= 0:
        raise RuntimeError('Incomplete numerical runtime preflight')
    return result


def doctor(runtime_path):
    release = verify()
    runtime = load(runtime_path)
    from .files import sha
    pin = read(ROOT/'runtime.lock.json')
    for kind, files in pin['files'].items():
        for name, expected in files.items():
            if sha(Path(runtime[kind])/name) != expected:
                raise ValueError('Pinned runtime differs: '+kind+'/'+name)
    if not shutil.which('bwrap'):
        raise ValueError('Linux bubblewrap is required; no unsandboxed fallback')
    cmd = command(runtime, [], ['/usr/bin/python3', '-c',
          'import json,numpy,scipy,jsonschema;print(json.dumps({"numpy":numpy.__version__,"scipy":scipy.__version__}))'])
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise RuntimeError('Runtime namespace failed: ' + p.stderr[-1500:])
    numerical = verify_numerical(runtime)
    return dict(status='READY', numerical_runtime=numerical, release=release, libraries=json.loads(p.stdout),
                runtime=runtime, api_calls=0)
