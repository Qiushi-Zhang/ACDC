"""Single-job client of the already-running memory-key development gateways.

No credential handling, provider HTTP or independent budget exists here. The
gateway reserves against the one durable ledger before its single dispatch.
Existing job identities may be resumed only with exactly the original payload.
"""
from pathlib import Path
import time
from .loop import canonical,digest
from .pricing import MODELS


class GatewayTransport:
    def __init__(self,task,http=None):
        if http is None:
            import requests
            http=requests
        self.http=http;self.task=task

    def call(self,kind,model,problem,request_id,deadline,max_output=4096,effort='medium'):
        provider=MODELS[model].provider;route=self.task['provider_gateways'][provider]
        required={'openai':('http://127.0.0.1:35383/','openai_us'),
                  'anthropic':('http://127.0.0.1:35382/','anthropic_global')}
        if (route['url'],route['profile'])!=required[provider]:raise ValueError('Unapproved provider gateway')
        identity='evidence_'+digest(request_id)
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError('Evidence deadline before dispatch')
        job=dict(id=identity,kind=kind,model=model,problem=problem,max_output=max_output,
                 effort=effort,timeout_seconds=min(180.,remaining))
        directory=Path(self.task['output'])/route['output_subdirectory']/identity
        state=self._status(route['url'],deadline)
        if identity in state['jobs']:
            # The original deadline duration is retained, not extended on resume.
            import json
            original=json.loads((directory/'job.json').read_text())
            if {k:v for k,v in original.items() if k!='timeout_seconds'}!={k:v for k,v in job.items() if k!='timeout_seconds'}:
                raise ValueError('Existing job identity has different inputs')
        else:
            if not state['credential_present'].get(provider):raise RuntimeError('Provider input not available')
            response=self.http.post(route['url']+'api/jobs',json=job,
                headers={'X-Development-Token':state['csrf']},timeout=min(5.,deadline-time.monotonic()),allow_redirects=False)
            if response.status_code!=202:raise RuntimeError('Gateway did not accept evidence job')
        while True:
            current=self._status(route['url'],deadline)['jobs'].get(identity,{})
            if current.get('status')=='COMPLETE':break
            if current.get('status')=='ERROR':
                # The frozen gateway may reject a completed provider response
                # solely for JSON syntax wrapping. Its native response and
                # settled receipt are still validated by the downstream tool;
                # no retry, gateway mutation or accounting change is needed.
                if current.get('error_type')=='JSONDecodeError':break
                raise RuntimeError('Evidence transport failed: '+current.get('error_type','unknown'))
            if time.monotonic()>=deadline:raise TimeoutError('Gateway job remains in flight; do not duplicate')
            time.sleep(min(.2,max(0,deadline-time.monotonic())))
        import json
        folder=directory/'calls'/digest(identity)
        exchange={k:json.loads((folder/(k+'.json')).read_text()) for k in ('request','response','receipt')}
        if exchange['receipt'].get('requested_model')!=model:raise ValueError('Wrong bound model')
        return dict(exchange=exchange,job_id=identity,job_directory=str(directory),gateway_status=current.get('status'),
                    gateway_error_type=current.get('error_type'))

    def _status(self,url,deadline):
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError('Evidence deadline reached')
        response=self.http.get(url+'api/status',timeout=min(5.,remaining),allow_redirects=False)
        if response.status_code!=200:raise RuntimeError('Gateway status unavailable')
        return response.json()
