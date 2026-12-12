"""Read-only exact-source verification; no runtime or provider calls."""
import json
import sys
from pathlib import Path
sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'pipeline'))
from mechascent.files import tree, digest
from mechascent.release import verify
expected = json.loads((root/'provenance/package_manifest.json').read_text())
actual = tree(root/'pipeline')
if actual != expected or digest(actual) != '2034db2c1529d091fcf7475451e7e6b75e5ac1177125fa27378bf68fefdd1499':
    raise SystemExit('Whole-package mismatch; do not run')
print(json.dumps(dict(status='PASS', files=len(actual), package_sha256=digest(actual), release=verify(), api_calls=0)))
