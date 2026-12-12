"""Pinned fresh-process disposable STEP export, exact original-source reload."""
import sys,json,hashlib
from pathlib import Path
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parents[4];sys.path.insert(0,str(P))
from mechascent.release import imports,verify
imports()
import bootstrap
bootstrap.activate()
from cad import objects
from outcomes import IntegrityFailure
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def execute(request):
    request=Path(request);control=json.loads(request.read_text());source=Path(control['source_step']);parts=Path(control['parts_dir'])
    if control.get('schema')!='exact-reload-native-step-audit179-v1' or verify()!=control['release'] or sha(source)!=control['source_step_sha256']:
        raise IntegrityFailure('INTEGRITY_HALT isolated audit source/version binding')
    expected=control['parts'];shapes=objects(source)
    if set(shapes)!=set(expected) or not expected:
        raise IntegrityFailure('INTEGRITY_HALT isolated audit occurrence population')
    records=[]
    for name,s in shapes.items():
        if Path(name).name!=name or name in ('.','..'):
            raise IntegrityFailure('INTEGRITY_HALT invalid native part name')
        raw=(parts/(name+'.brep')).read_text()
        if hashlib.sha256(raw.encode()).hexdigest()!=expected[name] or s.exportBrepToString()!=raw:
            raise IntegrityFailure('INTEGRITY_HALT original STEP reload differs from measured BRep: '+name)
        if not s.isValid():raise ValueError('Invalid independently reloaded native shape: '+name)
        if s.exportBrepToString()!=raw:
            raise IntegrityFailure('INTEGRITY_HALT isolated validity check mutated BRep: '+name)
        step=parts/(name+'.step');s.exportStep(str(step))
        if not step.is_file() or step.stat().st_size<=0:raise ValueError('Empty isolated STEP audit: '+name)
        records.append(dict(instance=name,exact_before_export=True,brep_sha256=expected[name],
                            step_sha256=sha(step),step_bytes=step.stat().st_size,
                            child_shape_unchanged_by_export=s.exportBrepToString()==raw))
    if sha(source)!=control['source_step_sha256']:
        raise IntegrityFailure('INTEGRITY_HALT original assembly STEP changed')
    result=dict(schema=control['schema'],request_sha256=sha(request),source_step_sha256=control['source_step_sha256'],release=control['release'],records=records,
                scope='Disposable audit STEP only; authoritative BRep files remain unchanged and feed the original FEM mesh path.')
    Path(control['receipt']).write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':
    request=Path(sys.argv[1]);control=json.loads(request.read_text())
    try:execute(request)
    except BaseException as exc:
        Path(control['failure']).write_text(json.dumps(dict(error_type=type(exc).__name__,reason=str(exc),protected=isinstance(exc,(IntegrityFailure,KeyboardInterrupt,SystemExit))),indent=2)+'\n')
        raise
