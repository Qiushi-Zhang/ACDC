import copy,json,math,shutil,threading,time,uuid
from pathlib import Path
import jsonschema
from .common import ROOT,BudgetStop,Cancelled,digest,now,redact,safe_files,write_json
from .engine import copy_tree,SYSTEM
from .efficient import EfficientAdapter,OPT_TOOLS,OPT_ENVIRONMENT
from .providers import ProviderError,request
from .research import Research
from .sandbox import Sandbox
from .preparation import WARNING, TOOL, packet_prompt, preparation_result

class Usage:
    def __init__(self,provider,limit):
        self.provider=provider;self.limit=limit;self.unknown_reserve=0
        self.data={k:0 for k in ('input','cached_input','cache_write_input','output','reasoning','gross','effective','requests')}
        self.data['estimated_usd']=0.
        from ..config import models
        self.prices=models()[limit['model']]
    def allowance(self,count):
        # Reserve uncached input pessimistically. Cache hits are not promised.
        remain=min(self.limit['effective_tokens']-self.data['effective']-self.unknown_reserve-count,
                   self.limit['gross_tokens']-self.data['gross']-self.unknown_reserve-count)
        maximum=min(self.limit['max_output_tokens'],remain)
        if maximum<1024:raise BudgetStop('Insufficient token reserve for the next request; cache hits cannot be assumed')
        return int(maximum)
    def add(self,u):
        i=u['input'];c=u.get('cached_input',0);w=u.get('cache_write_input',0);o=u['output']
        if min(i,c,w,o)<0 or c+w>i:raise ValueError('Invalid usage accounting')
        for k,v in {'input':i,'cached_input':c,'cache_write_input':w,'output':o,'reasoning':u.get('reasoning') or 0,'gross':i+o,'effective':i-c+o,'requests':1}.items():self.data[k]+=v
        from ..api import cost
        self.data['estimated_usd']+=float(cost(self.limit['model'],u))
        if self.data['effective']+self.unknown_reserve>self.limit['effective_tokens'] or self.data['gross']+self.unknown_reserve>self.limit['gross_tokens']:
            raise BudgetStop('Reported token budget exceeded')


class DesignerStage:
    def stage(self,name,role,current=None,prior=None,submission_complete=True):
        if role!="design":raise ValueError("Only designer stages use model calls")
        recovery=getattr(self,'_resume_stage',None) if role=='design' else None
        if recovery and name==recovery['name']:
            stage=self.root/'private'/name;inp=stage/'inputs'
            required=json.loads((inp/'contract.json').read_text())['required_files']
        else:
            recovery=None
            stage,inp,required=self.inputs(name,role,current,prior,submission_complete)
        lim=self.cfg['designer' if role=='design' else 'evaluator'];provider=lim['provider'];key=self.keys['anthropic' if provider=='claude' else provider]
        started=time.monotonic();deadline=started+lim['seconds'];usage=Usage(provider,lim)
        st={'status':'STARTING','role':role,'model':lim['model'],'reasoning':lim['reasoning'],'started':now(),'elapsed_seconds':0,'remaining_seconds':lim['seconds'],
            'calls':0,'tools':0,'usage':usage.data,'session_id':uuid.uuid4().hex,'uncertain_inflight_usage':False,'compactions':0}
        if recovery:
            st=copy.deepcopy(recovery['stage']);st.update(status='STARTING',phase='RECOVERING')
            st.pop('error',None);st.pop('finished',None)
            usage.data=st['usage'];usage.unknown_reserve=sum(x['reserved_tokens'] for x in st.get('transport_unknown_usage',[]))
            started=time.monotonic()-st['elapsed_seconds'];deadline=started+lim['seconds']
            self._resume_stage=None
        self.state['stages'][name]=st;self.state['current_stage']=name;self.save()
        instructions=SYSTEM.replace('Internet access is available in this private network namespace.',
            'Internet is available through the restricted web broker only; shell networking is disabled.' if role=='design' else 'Internet is available in this private network namespace.')
        instructions=instructions.replace('An ordinary final answer ends the session; files will be checked, but no extra coaching prompts are added.',
            'A final answer ends this stage and hands in the unchanged files for evaluation. Deterministic rejection receives an explained zero; only submit(final=false) requests correctable format feedback.')
        instructions+=f'\nBudget: {lim["seconds"]} seconds, {lim["effective_tokens"]} non-cache-input plus output tokens, {lim["gross_tokens"]} gross input plus output tokens. Output includes reasoning. Research, validation and formatting count. Cache hits cannot be promised: the controller reserves the next input count. Keep responses/tool output compact. Use compact with your own factual summary when context exceeds 64000 tokens; include file paths and unfinished work. No supervisor or extra engineering hints will arrive. Do not run other AI models.'
        if role=='design':
            instructions+='\nDo not run FEM/FEA. Focus on a complete CAD submission and executable assembly guide. Keep historical scores/comparisons only in reflection.md, never in build.py, CAD metadata, design_notes.txt or assembly_guide.md.'
            initial='Read task.txt, submission_guide.txt and contract.json in /inputs. Complete this design autonomously. '+('Read /inputs/previous for explicitly permitted earlier submissions and reports. Reflect and produce a complete redesigned submission.' if prior else 'This is D0. No earlier design, hidden rubric or feedback exists.')
        tools=copy.deepcopy(OPT_TOOLS)
        packet_text, packet_hashes = packet_prompt(ROOT/'designer_packet', inp)
        initial = packet_text + '\n\n' + initial
        instructions += '\n' + WARNING
        tools.append(copy.deepcopy(TOOL))
        st['submission_packet_hashes'] = packet_hashes
        st.setdefault('submission_requirements_acknowledged', False)
        if role=='design':
            for t in tools:
                if t['name']=='web':
                    t['description']='Search one approved domain or open/download an approved HTTPS URL. Only permitted-domain search results are returned. No shell/browser network bypass. See /inputs/network_policy.json.'
                    t['parameters']['properties']['domain']={'type':'string'}
        adapter=EfficientAdapter(provider,lim['model'],key,instructions,initial,tools,lim['reasoning'],'adaptive')
        if recovery:
            adapter.history=copy.deepcopy(recovery['checkpoint']['history'])
            if not recovery.get('pending_submit'):
                adapter.history.append({'role':'user','content':recovery.get('notice','Transport recovery: the prior API stream ended before a completed response; no partial tool calls from it were executed. Your saved conversation, files and logs are preserved. The tool worker was recreated, so previous background shell-job handles are unavailable; those processes are no longer running. Continue from the existing workspace within the remaining cumulative budget. Unknown interrupted-request usage is conservatively reserved, not reported as measured tokens.')})
            assert instructions==json.loads((stage/'session_manifest.json').read_text())['system']
        else:write_json(stage/'session_manifest.json',{'system':instructions,'initial_prompt':initial,'session_id':st['session_id'],'provider':provider,'model':lim['model'],'reasoning':lim['reasoning'],
            'input_hashes':{str(p.relative_to(inp)):digest(p) for p in safe_files(inp)}})
        sandbox=None;final=None;retry=0
        def heartbeat():
            st.update(elapsed_seconds=round(time.monotonic()-started,2),remaining_seconds=round(max(0,deadline-time.monotonic()),2),heartbeat=now());self.save()
        def checkpoint():write_json(stage/'checkpoint.json',{'history':adapter.history,'calls':st['calls']})
        try:
            sandbox=Sandbox(stage,deadline,self.cancel,memory_gib=lim['memory_gib'],tick=heartbeat,network=(role=='evaluation'));sandbox.start()
            (stage/'workspace/submission').mkdir(exist_ok=True)
            research=Research(stage/'workspace',self.cfg['designer_domains'],deadline,self.cancel)
            st['status']='RUNNING';self.event('stage_started',role+' / '+lim['model']+' / '+lim['reasoning'],name)
            if recovery and recovery.get('pending_submit'):
                call=recovery['pending_submit']
                try:
                    accepted=self.snapshot(stage,name,role,required,sandbox,deadline,False)
                    result={'accepted':True,'final':False};st['latest_snapshot']=str(accepted)
                except (ValueError,TypeError,KeyError,jsonschema.ValidationError) as e:
                    from .submission_feedback import brief_error
                    result={'accepted':False,'format_error':brief_error(e)}
                result['resource_status']={'remaining_seconds':round(max(0,deadline-time.monotonic())), 'effective_tokens_used':usage.data['effective'],'effective_token_limit':lim['effective_tokens'],'gross_tokens_used':usage.data['gross'],'unknown_transport_token_reserve':usage.unknown_reserve}
                write_json(stage/f'tool-{st["tools"]:04}.json',{'call':call,'result':result,'recovered_read_only_submission_check':True})
                adapter.results([(call['id'],result)])
                adapter.history.append({'role':'user','content':recovery['notice']});checkpoint()

            while True:
                if self.cancel.is_set():raise Cancelled('Cancelled by operator')
                if time.monotonic()>=deadline:raise BudgetStop('Wall-time limit reached')
                st['phase']='COUNTING';heartbeat();count,method=adapter.count(deadline,self.cancel)
                maximum=usage.allowance(count);path,payload=adapter.payload(maximum)
                st['request_reservation']={'input_tokens':count,'max_output_tokens':maximum,'next_completed_response':st['calls']+1} 
                st.update(phase='MODEL',context_input_tokens=count,count_method=method,uncertain_inflight_usage=True);heartbeat()
                try:r=self.api.request(provider,key,path,payload,deadline,self.cancel,True,tick=heartbeat)
                except ProviderError as e:
                    from .transport_recovery import is_transport_failure,reserve_unknown
                    if False:  # paid retries require explicit resume; never duplicate an uncertain call
                        reserve_unknown(st,usage,count,maximum,str(e))
                        st['automatic_transport_retries']=st.get('automatic_transport_retries',0)+1
                        self.event('transport_retry','Interrupted stream; no partial tools executed; unknown usage conservatively reserved',name)
                        write_json(stage/'transport_unknown_usage.json',st['transport_unknown_usage'])
                        checkpoint()
                        if self.cancel.wait(min(2,max(0,deadline-time.monotonic()))):raise Cancelled('Cancelled')
                        continue
                    if e.status in (429,503) and retry<self.cfg['transport_retries']:
                        retry+=1;st['uncertain_inflight_usage']=False;self.event('transport_retry','HTTP '+str(e.status),name)
                        if self.cancel.wait(min(10,max(0,deadline-time.monotonic()))):raise Cancelled('Cancelled')
                        continue
                    if e.status:st['uncertain_inflight_usage']=False
                    raise
                retry=0;st['uncertain_inflight_usage']=bool(st.get('transport_unknown_usage'));st['calls']+=1
                write_json(stage/f'response-{st["calls"]:04}.json',r);usage.add(r['usage'])
                self.event('response',f'{st["calls"]} responses; {usage.data["effective"]:,} non-cache tokens; {usage.data["cached_input"]:,} cache reads',name)
                if r.get('metadata',{}).get('model')!=lim['model']:
                    from ..attempt_outcomes import IntegrityFailure
                    raise IntegrityFailure('Provider model identity mismatch')
                if r['stop'] in ('max_tokens','incomplete'):
                    if provider=='openai' and (r.get('incomplete_details') or {}).get('reason')!='max_output_tokens':raise RuntimeError('Unexpected incomplete response')
                    native=copy.deepcopy(r['native'])
                    if provider=='openai':native=[x for x in native if x.get('type')!='function_call']
                    elif provider=='claude':native['content']=[x for x in native.get('content',[]) if x.get('type')!='tool_use']
                    adapter.accept({'native':native})
                    adapter.history.append({'role':'user','content':'Provider response length limit reached. No partial tool calls were executed. Continue the assigned task with the existing files and remaining budget.'})
                    checkpoint();continue
                if r['stop'] not in ('completed','end_turn','tool_use','stop_sequence','pause_turn'):raise RuntimeError('Unexpected provider stop: '+str(r['stop']))
                adapter.accept(r)
                if adapter.last_compaction:st['compactions']+=1
                checkpoint()
                if not r['calls']:
                    if r['stop']=='pause_turn':continue
                    try:final=self.snapshot(stage,name,role,required,sandbox,deadline,True)
                    except (ValueError,TypeError,KeyError,jsonschema.ValidationError) as e:
                        if getattr(self,'final_handoff_once',False):raise
                        from .submission_feedback import brief_error
                        error=brief_error(e);adapter.history.append({'role':'user','content':'Submission format/arithmetic check: '+error+'. Complete the required package autonomously.'})
                        self.event('format_feedback',error,name);checkpoint();continue
                    break
                results=[];compact=None
                for call in r['calls']:
                    st['tools']+=1;st['phase']='TOOL';heartbeat()
                    try:a=json.loads(call['arguments'])
                    except ValueError:a={}
                    self.event('tool_call',call['name']+': '+str(a.get('command',a.get('url',a.get('query',''))))[:500],name)
                    preparation = preparation_result(call['name'], a, st)
                    if preparation is not None:
                        result = preparation
                    elif call['name']=='submit':
                        try:
                            accepted=self.snapshot(stage,name,role,required,sandbox,deadline,bool(a.get('final',True)))
                            result={'accepted':True,'final':bool(a.get('final',True))}
                            st['latest_snapshot']=str(accepted)
                            if result['final']:final=accepted
                        except (ValueError,TypeError,KeyError,jsonschema.ValidationError) as e:
                            if bool(a.get('final',True)) and getattr(self,'final_handoff_once',False):raise
                            from .submission_feedback import brief_error
                            result={'accepted':False,'format_error':brief_error(e)}
                    elif call['name']=='compact':compact=str(a.get('summary',''));result={'accepted':True,'files_persist':True}
                    elif call['name']=='web' and role=='design':result=research.call(a)
                    elif call['name'] in ('shell','poll','view_image','web'):result=sandbox.call(call['name'],a)
                    else:result={'error':'Unknown tool'}
                    result['resource_status']={'remaining_seconds':round(max(0,deadline-time.monotonic())),
                        'effective_tokens_used':usage.data['effective'],'effective_token_limit':lim['effective_tokens'],'gross_tokens_used':usage.data['gross'],
                        'context_input_tokens':count,'context_summary_advisory':count>=64000,'unknown_transport_token_reserve':usage.unknown_reserve}
                    write_json(stage/f'tool-{st["tools"]:04}.json',{'call':call,'result':result})
                    results.append((call['id'],result))
                    if final:break
                if final:break
                adapter.results(results)
                if compact is not None:
                    write_json(stage/f'history-before-compact-{st["calls"]:04}.json',adapter.history)
                    adapter=EfficientAdapter(provider,lim['model'],key,instructions,initial+'\nYour own working-state summary:\n'+compact,tools,lim['reasoning'],'adaptive')
                    st['compactions']+=1;self.event('context_compacted','Agent-authored working-state summary; budgets unchanged',name)
                checkpoint()
            st['status']='SUBMITTED';st['submission']=str(final)
        except BudgetStop as e:st.update(status='BUDGET_EXCEEDED',error_type=type(e).__name__,error=str(e))
        except Cancelled as e:st.update(status='CANCELLED',error_type=type(e).__name__,error=str(e))
        except Exception as e:st.update(status='ERROR',error_type=type(e).__name__,error=redact(str(e),self.keys.values()))
        finally:
            if sandbox:sandbox.close()
            heartbeat();st['finished']=now();st['phase']='FINISHED';self.save()
            write_json(stage/'usage.json',st)
            self.event('stage_finished',st['status'],name)
        return final,st
