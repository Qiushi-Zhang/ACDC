"""Focused agent-owned sourcing with direct and hosted public web tools."""
from .attempt_outcomes import IntegrityFailure
import collections,copy,json,threading,time
from pathlib import Path
from .files import write
from .release import imports
from .agent_sourcing import decision,apply
from .sourcing_packet import build

def complete_history(response):
    accepted=copy.deepcopy(response)
    if response.get('stop')=='incomplete':
        accepted['native']=[x for x in accepted.get('native',[]) if x.get('type')!='function_call']
        accepted['calls']=[]
        response['calls']=[]
    return accepted


def base_tools():
    from mechascent.harness_protocol import BY_NAME,obj,TEXT
    return [copy.deepcopy(BY_NAME[n]) for n in ['read_source','submit_sourcing_result']]+[
        dict(name='get_measurement',description='Read complete original CAD measurement by exact measurement member ID listed in packet.',parameters=obj(member=TEXT)),
        dict(name='read_document',description='Read an original submitted text file, paged by characters; no JSON pointers. Names listed in packet.',parameters=obj(file=TEXT,start=dict(type='integer',minimum=0),limit=dict(type='integer',minimum=1,maximum=12000)))]


def tools():
    from .sourcing_compact import tools as compact_tools
    return compact_tools()


def needs_finalization(calls,actions,usage,limits):
    return (calls>=limits['api_calls']-1 or actions>=limits['actions']-1
                or usage['input']+usage['output']>=0.75*limits['gross_tokens']
                or usage['input']-usage['cached_input']+usage['output']>=0.75*limits['effective_tokens'])


def evaluate(source, raw, target, spec, limits, api, key, deadline, check=lambda:None, measurement_backend=None):
    from mechascent.agent.providers import Adapter
    from .sourcing_web import enable
    from .sourcing_compact import reader as web_reader, compact_packet, expand_groups
    from jsonschema import validate,ValidationError
    imports();from registry import CRITERIA
    target=Path(target);target.mkdir(exist_ok=False)
    from .agent_sourcing import context
    from .harness_engine import dispatch
    from .files import tree,digest
    members=sorted({m for u in context(raw)['sourcing_population'] for m in u['members']})
    args=dict(members=members)
    measured=(measurement_backend or dispatch)(Path(source),target,target/'measurements','sourcing_measurements',args,deadline)
    from .release import verify
    if measured.get('binding') != dict(inputs=tree(Path(source)),tool='sourcing_measurements',arguments_sha256=digest(args),release=verify()):
        raise IntegrityFailure('Sourcing measurement input/provenance mismatch')
    if measured.get('status')!='MEASURED':raise RuntimeError('Sourcing measurement failure')
    packet,measurements=build(source,raw,measured['measurements'])
    write(target/'packet.json',packet)
    before=copy.deepcopy([r for r in raw['benchmark_report']['criteria'] if r['id']!='SRC-01'])
    started=time.monotonic()
    reader=web_reader(target/'sources',deadline);definitions=tools();schema={t['name']:t['parameters'] for t in definitions}
    adapter=Adapter('openai',spec['model'],key,(Path(__file__).with_name('sourcing_brief.txt')).read_text(),json.dumps(compact_packet(packet),separators=(',',':')),definitions,spec['reasoning'])
    usage=collections.Counter();events=[];calls=0;actions=0;row=None;failure=None
    try:
        while row is None:
            check()
            if time.monotonic()>=deadline:raise TimeoutError('Sourcing session deadline')
            if calls>=limits['api_calls']:raise TimeoutError('Sourcing session API cap')
            if usage['input']+usage['output']>=limits['gross_tokens'] or usage['input']-usage['cached_input']+usage['output']>=limits['effective_tokens']:raise TimeoutError('Sourcing session token cap')
            finalize=needs_finalization(calls,actions,usage,limits)
            if finalize:
                adapter.history.append(dict(role='user',content='Finalize now with collected evidence. Unsupported units must explicitly be UNVERIFIED; never invent a match.'))
            path,body=adapter.payload(limits['max_output_tokens'])
            if finalize:body['tool_choice']={'type':'function','name':'submit_sourcing_groups'}
            else:enable(body)
            calls+=1
            # Sourcing must not depend on a second provider endpoint just to
            # count the next input. Actual usage still comes from the response;
            # the budget layer reserves the configured context ceiling first.
            response=api.request('openai',key,path,body,deadline,threading.Event(),True,
                                 input_count_mode='context_ceiling')
            usage.update(response['usage'])
            accepted=complete_history(response)
            adapter.accept(accepted);replies=[]
            web_ids=reader.accept(response)
            events.append(dict(tool='hosted_web',actions=[x for x in response.get('native',[]) if x.get('type')=='web_search_call'],evidence_ids=web_ids))
            if response.get('stop')=='incomplete':
                adapter.history.append(dict(role='user',content='Previous response hit its output limit. No incomplete function was executed. Submit concise reasons, one per unit; reuse source references. Completed research remains available.'))
            elif not response.get('calls'):
                adapter.history.append(dict(role='user',content='Publish the complete per-unit judgment with submit_sourcing_groups, using explicit UNVERIFIED for any units that bounded evidence cannot establish.'))
            for call in response.get('calls',[]):
                if row is not None:
                    replies.append((call['id'],dict(status='NOT_EXECUTED_ALREADY_COMPLETE')));continue
                if actions>=limits['actions']:raise TimeoutError('Sourcing session action cap')
                actions+=1;name=call['name'];args=call['arguments']
                try:
                    args=json.loads(args) if isinstance(args,str) else args
                    validate(args,schema[name])
                    if name=='read_source':answer=reader.page(args['url'],args['start'],args['limit'])
                    elif name=='source_links':answer=reader.links(args['url'],args['start'],args['limit'])
                    elif name=='find_source':answer=reader.find(args['url'],args['query'],args['start'])
                    elif name=='get_measurement':answer=measurements[args['member']]
                    elif name=='read_document':
                        if args['file'] not in packet['documents']:raise ValueError('Choose a listed document')
                        text=(Path(source)/args['file']).read_text();answer=dict(text=text[args['start']:args['start']+args['limit']],total_characters=len(text))
                    else:
                        reader.integrity();candidate=decision(packet['units'],expand_groups(args['groups'],packet['units']),reader.records,spec,packet['input_hashes'],CRITERIA['SRC-01']['weight'])
                        merged=apply(raw,candidate,CRITERIA)
                        assert before==[r for r in merged['benchmark_report']['criteria'] if r['id']!='SRC-01']
                        write(target/'merged_report.json',merged);row=candidate;answer=dict(status='COMPLETE',points=row['points'])
                    events.append(dict(tool=name,args=args,status=answer.get('status'),response=answer))
                except (ValueError,KeyError,IndexError,ValidationError) as exc:
                    answer=dict(status='INVALID_TOOL_INPUT',reason=str(exc));events.append(dict(tool=name,args=args,response=answer))
                replies.append((call['id'],answer));write(target/'events.json',events)
            adapter.results(replies)
            if web_ids:
                adapter.history.append(dict(role='user',content=json.dumps({'host_recorded_web_evidence_ids':web_ids,'instruction':'Use these exact URL IDs for citations; provenance only, not product verification.'})))
            write(target/'progress.json',dict(api_calls=calls,actions=actions,hosted_actions=sum(len(e.get('actions',[])) for e in events),usage=dict(usage)))
    except Exception as exc:
        # Preserve errors, without credentials or provider body dumps.
        failure=dict(type=type(exc).__name__,reason=str(exc) if type(exc).__name__!='ProviderError' else 'Provider transport error; no product verdict inferred',http_status=getattr(exc,'status',None))
    check();result=dict(status='COMPLETE' if row else 'EVALUATOR_ERROR',sourcing=row,failure=failure,
        api_attempts=calls,actions=actions,hosted_actions=sum(len(e.get('actions',[])) for e in events),usage=dict(usage),elapsed_seconds=time.monotonic()-started,other16_exact=row is not None)
    write(target/'result.json',result);return result
