"""Pin read-only legacy numerical primitives; no legacy controller imports."""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BINDING=json.loads((ROOT/'baseline_binding.json').read_text())
LEGACY=Path(BINDING['path'])
def verify():
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    assert digest(LEGACY/'release_manifest.json')==BINDING['manifest_sha256']
    manifest=json.loads((LEGACY/'release_manifest.json').read_text())
    assert all(digest(LEGACY/k)==v for k,v in manifest.items())
    return BINDING
def activate():
    verify()
    if str(LEGACY) not in sys.path:sys.path.append(str(LEGACY))
