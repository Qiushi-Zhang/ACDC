import hashlib
import json
import os
from pathlib import Path

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)

def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()

def write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(obj, indent=2, allow_nan=False) + '\n')
    temp.chmod(0o600)
    os.replace(temp, path)

def tree(root):
    result = {}
    total = 0
    for p in sorted(Path(root).rglob('*')):
        if p.is_symlink():
            raise ValueError('Symlinks are not accepted')
        if p.is_dir():
            continue
        if not p.is_file() or p.stat().st_nlink != 1:
            raise ValueError('Only regular unlinked files are accepted')
        total += p.stat().st_size
        if total > 1024**3 or len(result) >= 10000:
            raise ValueError('Artifact limits exceeded')
        result[str(p.relative_to(root))] = sha(p)
    return result
