import json
import time
from pathlib import Path
from ..config import ROOT
from ..files import sha as digest, write as write_json, tree

def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

def safe_files(root, limit=1024**3):
    return [Path(root) / name for name in tree(root)]

def redact(text, keys):
    for key in keys:
        if key:
            text = str(text).replace(key, '[REDACTED]')
    return str(text)

class BudgetStop(RuntimeError): pass
class Cancelled(RuntimeError): pass
