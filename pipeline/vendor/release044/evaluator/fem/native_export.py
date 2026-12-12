"""Strict native handoff with a detached, disposable STEP audit export."""
import hashlib,json

def native_export(shape,shape_factory,step_path,name):
    # The translator may mutate topology flags. Never give it the measured shape.
    brep=shape.exportBrepToString()
    clone=shape_factory();clone.importBrepFromString(brep)
    valid=clone.isValid();roundtrip=clone.exportBrepToString()
    if not valid or roundtrip!=brep:
        detail=dict(instance=name,original_valid=shape.isValid(),clone_valid=valid,
          exact_serialization=roundtrip==brep,
          before_sha256=hashlib.sha256(brep.encode()).hexdigest(),
          roundtrip_sha256=hashlib.sha256(roundtrip.encode()).hexdigest(),
          changed_line_count=sum(a!=b for a,b in zip(brep.splitlines(),roundtrip.splitlines()))+abs(len(brep.splitlines())-len(roundtrip.splitlines())))
        raise ValueError('Native FEM BRep did not round-trip exactly: '+json.dumps(detail,sort_keys=True))
    clone.exportStep(str(step_path))
    if shape.exportBrepToString()!=brep:
        raise ValueError('Detached STEP audit export changed measured native BRep: '+name)
    return brep


def native_export_batch(shapes,source_step,parts_dir):
    """Exact native BReps plus disposable STEP audits in a fresh interpreter.

    Reload the same original STEP in the pinned child and require byte equality
    to every measured parent BRep before its audit export. No normalized clone,
    geometric approximation, or STEP-derived mesh replaces the original BRep.
    """
    import subprocess,sys
    from pathlib import Path
    # The integrated extraction subprocess intentionally strips PYTHONPATH.
    # Resolve this frozen package from this module, never from ambient state.
    sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
    from mechascent.release import imports,verify
    imports()
    from outcomes import IntegrityFailure
    source_step=Path(source_step);parts_dir=Path(parts_dir)
    def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    def dump(path,value):Path(path).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
    names=list(shapes)
    if not names or any(not isinstance(n,str) or Path(n).name!=n or n in ('.','..') for n in names):
        raise IntegrityFailure('INTEGRITY_HALT invalid native part names')
    breps={n:s.exportBrepToString() for n,s in shapes.items()}
    for n,s in shapes.items():
        if not s.isValid():raise ValueError('Invalid measured native shape: '+n)
        if s.exportBrepToString()!=breps[n]:
            raise IntegrityFailure('INTEGRITY_HALT validity inspection changed native shape: '+n)
    original_step_sha=sha(source_step)
    parts_dir.mkdir(parents=True,exist_ok=True)
    for n,text in breps.items():(parts_dir/(n+'.brep')).write_text(text)
    request=parts_dir.parent/'native_step_audit_request.json'
    receipt=parts_dir.parent/'native_step_audit_receipt.json'
    failure=parts_dir.parent/'native_step_audit_failure.json'
    if any(p.exists() for p in (request,receipt,failure)):
        raise IntegrityFailure('INTEGRITY_HALT native audit destination already claimed')
    control=dict(schema='exact-reload-native-step-audit179-v1',source_step=str(source_step.resolve()),
                 source_step_sha256=original_step_sha,parts_dir=str(parts_dir.resolve()),
                 parts={n:hashlib.sha256(text.encode()).hexdigest() for n,text in breps.items()},
                 release=verify(),receipt=str(receipt.resolve()),failure=str(failure.resolve()))
    dump(request,control)
    try:
        child=subprocess.run([sys.executable,str(Path(__file__).with_name('native_step_worker.py')),str(request)],timeout=120)
        if child.returncode or not receipt.exists():
            problem=json.loads(failure.read_text()) if failure.exists() else {}
            if problem.get('protected') is True:
                raise IntegrityFailure('INTEGRITY_HALT isolated native audit refused: '+str(problem.get('reason')))
            raise ValueError('Isolated native STEP audit failed; see '+str(failure))
        observed=json.loads(receipt.read_text())
        records=observed.get('records',[])
        if observed.get('request_sha256')!=sha(request) or observed.get('source_step_sha256')!=original_step_sha or observed.get('release')!=control['release'] or len(records)!=len(names) or {r.get('instance') for r in records}!=set(names):
            raise IntegrityFailure('INTEGRITY_HALT incomplete or unbound isolated native audit receipt')
        for row in records:
            n=row['instance'];step=parts_dir/(n+'.step')
            if row.get('exact_before_export') is not True or row.get('brep_sha256')!=control['parts'][n] or not step.is_file() or not step.stat().st_size or sha(step)!=row.get('step_sha256'):
                raise IntegrityFailure('INTEGRITY_HALT invalid isolated STEP audit for '+n)
        return breps
    finally:
        if sha(source_step)!=original_step_sha:
            raise IntegrityFailure('INTEGRITY_HALT original assembly STEP changed during native audit')
        for n,s in shapes.items():
            if s.exportBrepToString()!=breps[n] or (parts_dir/(n+'.brep')).read_text()!=breps[n]:
                raise IntegrityFailure('INTEGRITY_HALT isolated STEP audit changed measured native BRep: '+n)
