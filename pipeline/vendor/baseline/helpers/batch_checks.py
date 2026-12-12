"""Sequential finite jobs with bounded console output, durable logs, exact-input cache.
JSON: {jobs:[{id,argv:[...],cwd,inputs:[paths],outputs:[paths],timeout_seconds?}]}.
Declare helper/version files as inputs too. No engineering conclusions inferred.
"""
import argparse,hashlib,json,os,signal,subprocess,time
from pathlib import Path
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(manifest,summary):
    summary=Path(summary);summary.parent.mkdir(parents=True,exist_ok=True);cache=summary.parent/(summary.stem+'_jobs');cache.mkdir(exist_ok=True);rows=[];ids=set()
    for job in manifest['jobs']:
        start=time.monotonic();name=job['id']
        if not name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in name) or name in ids:raise ValueError('Unique safe job ID required')
        ids.add(name);meta=cache/(name+'.json');log=cache/(name+'.log');row={'id':name,'cached':False,'exit_code':None,'log':str(log)}
        try:
            if not job.get('inputs') or not job.get('outputs'):raise ValueError('Declare dependencies and outputs')
            cwd=Path(job.get('cwd','.')).resolve();inputs=[(cwd/p).resolve() for p in job['inputs']];outputs=[(cwd/p).resolve() for p in job['outputs']]
            payload={'argv':job['argv'],'cwd':str(cwd),'inputs':{str(p):sha(p) for p in inputs},'timeout_seconds':job.get('timeout_seconds')}
            fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            old=json.loads(meta.read_text()) if meta.exists() else {}
            if old.get('fingerprint')==fingerprint and old.get('exit_code')==0 and all(p.exists() and old.get('outputs',{}).get(str(p))==sha(p) for p in outputs):row.update(cached=True,exit_code=0)
            else:
                with log.open('wb') as stream:
                    proc=subprocess.Popen(job['argv'],cwd=cwd,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
                    try:row['exit_code']=proc.wait(timeout=job.get('timeout_seconds'))
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid,signal.SIGKILL);proc.wait();row.update(exit_code=124,error='Declared per-job watchdog expired')
                if row['exit_code']==0 and not all(p.is_file() for p in outputs):row.update(exit_code=125,error='Expected output absent')
                meta.write_text(json.dumps({'fingerprint':fingerprint,'dependencies':payload,'exit_code':row['exit_code'],'outputs':{str(p):sha(p) for p in outputs if p.is_file()}},indent=2))
            if row['exit_code']!=0 and log.exists():row['error_tail']=log.read_bytes()[-1800:].decode(errors='replace')
        except Exception as e:row['error']=str(e)
        row['elapsed_seconds']=round(time.monotonic()-start,4);rows.append(row);summary.write_text(json.dumps({'jobs':rows,'complete':False},indent=2))
    result={'jobs':rows,'complete':True,'all_commands_succeeded':all(x['exit_code']==0 for x in rows)};summary.write_text(json.dumps(result,indent=2));return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('manifest');p.add_argument('summary');a=p.parse_args();print(json.dumps(run(json.loads(Path(a.manifest).read_text()),a.summary)))
