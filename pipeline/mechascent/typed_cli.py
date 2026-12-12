"""Credential-free preflight: python -m mechascent.typed_cli SUBMISSION."""
import json,sys
from pathlib import Path
from .release import imports,verify

def main():
    verify();imports()
    source=Path(sys.argv[1]).resolve()
    if not (source/'submission_contract.json').is_file():
        result=dict(status='REJECTED_INPUT',issues=[dict(path='submission_contract.json',reason='Strict typed contract170 is required')])
    else:
        from compiler import compile_submission
        result=compile_submission(source,'benchmark');result.pop('documents',None)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result['status']=='READY' else 2

if __name__=='__main__':raise SystemExit(main())
