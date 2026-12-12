import sys
from pathlib import Path
from .config import ROOT, read
from .files import sha, digest

SOURCE = ROOT / 'vendor/release044'
BASELINE = ROOT / 'vendor/baseline'

def verify():
    lock = read(ROOT / 'release.lock.json')
    actual = {str(p.relative_to(SOURCE)): sha(p) for p in SOURCE.rglob('*')
              if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
    if actual != lock['files'] or digest(actual) != lock['source_sha256']:
        raise ValueError('Frozen evaluator hash mismatch; refuse evaluation')
    binding = read(SOURCE / 'evaluator/engine/baseline_binding.json')
    if sha(BASELINE / 'release_manifest.json') != binding['manifest_sha256']:
        raise ValueError('Baseline manifest changed')
    baseline = read(BASELINE / 'release_manifest.json')
    if any(sha(BASELINE / p) != h for p, h in baseline.items()):
        raise ValueError('Baseline source changed')
    return dict(release_id=lock['release_id'], source_sha256=lock['source_sha256'],
                files=len(actual), baseline_files=len(baseline))

def imports():
    # Frozen algorithm modules are reused directly; no monkey patches.
    for path in [SOURCE, SOURCE / 'evaluator/engine']:
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
