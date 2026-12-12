"""Frozen development snapshot and bounded, credential-free CAD worker runner."""
import json,os,shutil,signal,subprocess,time
from hashlib import sha256
from pathlib import Path
from .loop import canonical,digest

RUNTIME=Path('/home/qiushi/Desktop/kimi test/.runtime/squashfs-root')


def hashes(root):
    root=Path(root)
    result={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for d in ('evaluator','supervisor')
        for p in sorted((Path(root)/d).rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}
    entry=root/'run_mechanical_supervisor.py'
    if entry.exists():result[entry.name]=sha256(entry.read_bytes()).hexdigest()
    return result


def snapshot(root,target,configuration=None):
    root=Path(root).resolve();target=Path(target).resolve()
    if target.exists():raise ValueError('Snapshot already exists; never overwrite a running evaluator')
    expected=hashes(root);target.mkdir(parents=True)
    for directory in ('evaluator','supervisor'):
        shutil.copytree(root/directory,target/directory,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    if (root/'run_mechanical_supervisor.py').exists():shutil.copyfile(root/'run_mechanical_supervisor.py',target/'run_mechanical_supervisor.py')
    if hashes(root)!=expected or hashes(target)!=expected:raise ValueError('Development files changed while snapshotting')
    manifest=dict(schema='development-execution-snapshot-v1',source_hashes=expected,sha256=digest(expected),
                  published_release=False,validated_acceptance=False)
    if configuration is not None:
        (target/'runtime_task.json').write_text(canonical(configuration)+'\n')
        manifest['configuration_sha256']=sha256((target/'runtime_task.json').read_bytes()).hexdigest()
    (target/'snapshot.json').write_text(canonical(manifest)+'\n')
    for p in target.rglob('*'):
        if p.is_file():p.chmod(0o444)
        elif p.is_dir():p.chmod(0o555)
    target.chmod(0o555);return manifest


def worker(frozen,source,output,deadline,catalog=None,previous=None):
    frozen=Path(frozen).resolve();output=Path(output).resolve();source=Path(source).resolve()
    if output.exists():raise ValueError('Worker output already exists; do not duplicate an attempt')
    scratch=output.parent/(output.name+'_runtime');scratch.mkdir(exist_ok=False)
    manifest=json.loads((frozen/'snapshot.json').read_text())
    if hashes(frozen)!=manifest['source_hashes']:raise ValueError('Frozen execution source changed')
    binding=json.loads((frozen/'evaluator/engine/baseline_binding.json').read_text());legacy=Path(binding['path'])
    env=dict(PATH='/usr/bin:/bin',PYTHONPATH=':'.join(map(str,[RUNTIME/'usr/lib',frozen,frozen/'evaluator/engine',legacy,legacy/'helpers'])),
        PYTHONDONTWRITEBYTECODE='1',QT_QPA_PLATFORM='offscreen',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',
        XDG_CACHE_HOME=str(scratch/'cache'),XDG_CONFIG_HOME=str(scratch/'config'),TMPDIR=str(scratch))
    command=[str(RUNTIME/'AppRun'),'python',str(frozen/'evaluator/engine/worker.py'),str(source),str(output),'--scope','benchmark']
    if catalog is not None:command+=['--catalog',str(Path(catalog).resolve())]
    if previous is not None:command+=['--previous',str(Path(previous).resolve())]
    start=time.monotonic();remaining=deadline-start
    if remaining<=0:raise TimeoutError('Mechanical deadline before dispatch')
    with (scratch/'worker.log').open('w') as log:
        p=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:p.wait(timeout=remaining)
        except BaseException:
            if p.poll() is None:os.killpg(p.pid,signal.SIGKILL)
            p.wait();raise
    unchanged=hashes(frozen)==manifest['source_hashes']
    (scratch/'execution.json').write_text(canonical(dict(returncode=p.returncode,elapsed_seconds=time.monotonic()-start,
        snapshot_sha256=manifest['sha256'],source_unchanged=unchanged,command=command,paid_calls=0,
        runtime_sha256=sha256((RUNTIME/'AppRun').read_bytes()).hexdigest(),environment='Explicit minimal CAD runtime; no ambient credential/environment reads'))+'\n')
    if p.returncode or not unchanged:raise RuntimeError('Frozen mechanical execution failed; inspect local worker log')
    return json.loads((output/'result.json').read_text())
