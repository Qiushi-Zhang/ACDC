"""Strict shared numerical dependency identity check; never auto-repin."""
import hashlib
import json
import re
from pathlib import Path


def verify_runtime(binding):
    binding = Path(binding)
    payload = json.loads(binding.read_text())
    files = payload.get('files')
    if not isinstance(files, dict) or not files:
        raise ValueError('Numerical runtime binding is empty or malformed')
    for name, expected in files.items():
        path = Path(name)
        if not path.is_absolute() or not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
            raise ValueError('Malformed numerical runtime pin: ' + str(name))
        if not path.is_file():
            raise ValueError('Numerical runtime missing: ' + name)
        with path.open('rb') as handle:
            actual = hashlib.file_digest(handle, 'sha256').hexdigest()
        if actual != expected:
            raise ValueError('Numerical runtime changed: ' + name)
    return dict(status='PASS', files=len(files), binding_sha256=hashlib.sha256(binding.read_bytes()).hexdigest())


if __name__ == '__main__':
    import sys
    print(json.dumps(verify_runtime(sys.argv[1])))
