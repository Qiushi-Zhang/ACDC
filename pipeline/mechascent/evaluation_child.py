"""Internal subprocess entry; stdin is an ephemeral private control pipe."""
import json
import sys
from pathlib import Path
from .api import BudgetedAPI
from .evaluate import evaluate

def main():
    control={}
    try:
        control=json.loads(sys.stdin.read(65537))
        if set(control)!={'source','output','config','ledger','keys','local_only'}:
            raise ValueError('Invalid evaluator control')
        out=Path(control['output'])
        api=None if control['local_only'] else BudgetedAPI(control['ledger'],control['config']['provider_caps_usd'],out.parent/(out.name+'_api'))
        evaluate(control['source'],out,control['config'],api,control['keys'],control['local_only'])
    except BaseException as exc:
        if set(control)=={'source','output','config','ledger','keys','local_only'}:
            from .inspection import exception_issue,VERSION
            from .files import write
            target=Path(control['output'])/'child_failure.json'
            try:
                if not target.exists():
                    write(target,dict(protocol=VERSION,issue=exception_issue('runtime_child',exc),
                                      disposition='RUNTIME_HALT',agent_calls=0,score=None))
            except OSError:pass
        print(json.dumps({'status':'EVALUATOR_ERROR','error_type':type(exc).__name__}))
        return 1
    finally:
        control.get('keys',{}).clear()
    return 0

if __name__=='__main__':sys.exit(main())
