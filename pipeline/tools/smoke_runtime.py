"""Offline runtime and sandbox integration check. No model or paid API calls."""
import json,sys,threading,time
from pathlib import Path
from mechascent import runtime
from mechascent.agent import sandbox
from mechascent.files import write

if __name__=='__main__':
    config,out=sys.argv[1:];out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    sandbox.SETTINGS=runtime.load(config)
    stage=out/'designer';stage.mkdir();(stage/'inputs').mkdir();(stage/'inputs/public.txt').write_text('only public input')
    s=sandbox.Sandbox(stage,time.monotonic()+40,threading.Event(),memory_gib=1,network=False)
    try:
        s.start()
        result=s.call('shell',{'command':'python3 -c "import pathlib,json;print(json.dumps({\'inputs\':pathlib.Path(\'/inputs/public.txt\').read_text(),\'host_home_exists\':pathlib.Path(\'/home/qiushi\').exists(),\'cadquery\':__import__(\'cadquery\').__version__}))"','timeout_seconds':20,'yield_seconds':20})
        captured=result['output']
        while result.get('running'):
            result=s.call('poll',{'job_id':result['job_id'],'wait_seconds':60})
            captured+=result['output']
        parsed=json.loads(captured.strip());result['captured_output']=captured
        assert result['exit_code']==0 and parsed['inputs']=='only public input' and parsed['host_home_exists'] is False and parsed['cadquery']
        write(out/'result.json',dict(status='PASS',result=result,paid_calls=0))
        print(json.dumps(result))
    finally:s.close()
