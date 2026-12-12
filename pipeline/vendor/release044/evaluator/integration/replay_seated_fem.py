"""Offline unscored diagnostic from an immutable experiment's verified evidence.

Does not resume a controller, alter a design, spend model tokens or write an
official score. Source, original release, preflight and report must all bind.
Usage: python3 replay_seated_fem.py WORKER PRIOR_RELEASE NEW_OUTPUT [--prepare-only]
The compiled packet can also be consumed by fem/integrated.py in a clean env.
"""
import argparse,hashlib,json,sys,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine'))
from fem_adapter import conditional_admission

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def binding(root):
    return {str(p.relative_to(root)):sha(p) for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='pilot_release.json'}

def prepare(worker,prior_release):
    worker=worker.resolve();prior_release=prior_release.resolve()
    pre=read(worker/'preflight.json');raw=read(worker/'result.json')
    manifest=read(prior_release/'pilot_release.json')
    for n,h in manifest['files'].items():
        p=(prior_release/n).resolve()
        if not p.is_relative_to(prior_release) or not p.is_file() or sha(p)!=h:raise ValueError('Prior release changed')
    if pre['status']!='READY' or not raw['source_unchanged'] or pre['scope']!='benchmark' or raw['scope']!='benchmark':raise ValueError('No valid admitted full-format snapshot')
    if pre['input_hashes']!=raw['input_hashes']:raise ValueError('Preflight/report input mismatch')
    if set(raw['expected_obligations'])!=set(raw['checked_obligations']) or {j['id'] for j in pre['jobs']}!=set(raw['expected_obligations']):raise ValueError('Prior obligation coverage mismatch')
    if len({r['id'] for r in raw['results']})!=len(raw['results']):raise ValueError('Duplicate results')
    for n,h in raw['code_binding'].items():
        if manifest['files'].get(n)!=h:raise ValueError('Prior result/release binding mismatch')
    source=Path(pre['source']).resolve()
    for n,h in pre['input_hashes'].items():
        p=(source/n).resolve()
        if not p.is_relative_to(source) or not p.is_file() or sha(p)!=h:raise ValueError('Changed/unsafe original submission')
    docs={n:read(source/n) for n in pre['input_hashes'] if n.endswith('.json')}
    docs['_nominal_extensions']=raw['nominal_extension_interpretation']
    if docs['_nominal_extensions']!=pre['nominal_extension_interpretation']:raise ValueError('Interpretation binding differs')
    ctx=dict(scope='benchmark',compiled=pre,source=str(source),documents=docs,
        job_results={r['id']:r for r in raw['results']},code_binding=binding(ROOT))
    packet,gaps=conditional_admission(ctx)
    receipt=dict(schema='offline-seated-replay-v1',source=str(source),input_hashes=pre['input_hashes'],
        prior_report_sha256=sha(worker/'result.json'),prior_preflight_sha256=sha(worker/'preflight.json'),
        prior_release_manifest_sha256=sha(prior_release/'pilot_release.json'),
        new_model_calls=0,official_scores_modified=False,admission_gaps=gaps)
    return packet,receipt

def run(worker,prior_release,out,prepare_only=False):
    source=Path(read(worker/'preflight.json')['source']).resolve()
    out=out.resolve()
    if any(out.is_relative_to(p.resolve()) for p in (worker,prior_release,source,ROOT)):raise ValueError('Diagnostic output must not overwrite inputs, worker or releases')
    out.mkdir(parents=True,exist_ok=False)
    packet,receipt=prepare(worker,prior_release)
    (out/'replay_receipt.json').write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n')
    if packet is None:
        (out/'result.json').write_text(json.dumps(dict(status='MODEL_ADMISSION_GAP',physical_strength_verdict=None,score=None,gaps=receipt['admission_gaps']),indent=2)+'\n');return
    (out/'prepared_packet.json').write_text(json.dumps(packet,indent=2,allow_nan=False)+'\n')
    if prepare_only:return
    sys.path.insert(0,str(ROOT/'fem'));from runtime_env import clean_env
    start=time.monotonic()
    with (out/'runner.log').open('w') as log:
        proc=subprocess.run(['/usr/bin/python3',str(ROOT/'fem/integrated.py'),str(out)],
            input=json.dumps(packet,allow_nan=False),text=True,env=clean_env(out),stdout=log,stderr=subprocess.STDOUT,timeout=7200)
    if binding(ROOT)!=packet['code_binding']:raise ValueError('Diagnostic code changed')
    if any(sha(source/n)!=h for n,h in packet['input_hashes'].items()):raise ValueError('Source changed')
    (out/'execution_audit.json').write_text(json.dumps(dict(status='COMPLETE' if proc.returncode==0 else 'EVALUATOR_ERROR',
        seconds=time.monotonic()-start,returncode=proc.returncode,new_model_calls=0,source_unchanged=True,code_unchanged=True,
        official_scores_modified=False),indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('worker',type=Path);p.add_argument('prior_release',type=Path);p.add_argument('output',type=Path);p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    run(a.worker,a.prior_release,a.output,a.prepare_only)
