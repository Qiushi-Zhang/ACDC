"""Native provider protocols; no model-specific engineering prompts."""
import copy, json, multiprocessing, time
from urllib.parse import urlsplit
import requests
from .common import ROOT, Cancelled, BudgetStop
from .chat_design import (
    CHAT_PATH, DEEPSEEK_BASE, DESIGN_PROVIDERS, chat_output_parameter, input_reserve, qwen_base, thinking_parameters,
)
from ..attempt_outcomes import IntegrityFailure

BASES={'openai':'https://api.openai.com/v1','claude':'https://api.anthropic.com/v1','kimi':'https://api.moonshot.ai/v1',
       'deepseek':DEEPSEEK_BASE}

def load_bases(path):
    values=dict(BASES)
    if path.exists():
        for provider,url in json.loads(path.read_text()).items():
            parsed=urlsplit(url)
            allowed={'openai':{'api.openai.com','us.api.openai.com','eu.api.openai.com'},'claude':{'api.anthropic.com'},'kimi':{'api.moonshot.ai','api.moonshot.cn'}}
            if provider not in allowed or parsed.scheme!='https' or parsed.hostname not in allowed[provider] or parsed.netloc!=parsed.hostname or parsed.path.rstrip('/')!='/v1' or parsed.query or parsed.fragment:
                raise ValueError('Invalid official provider endpoint: '+provider)
            values[provider]=url.rstrip('/')
    return values

BASES=load_bases(ROOT/'config/providers.json')

def configure_designer_endpoint(provider, base):
    if provider == 'qwen':
        BASES[provider] = qwen_base(base)
    elif provider == 'deepseek' and base.rstrip('/') in {DEEPSEEK_BASE, 'https://api.deepseek.com'}:
        BASES[provider] = DEEPSEEK_BASE
    else:
        raise ValueError('Use the official DeepSeek API endpoint for DeepSeek')

def headers(provider,key):
    if provider=='claude': return {'x-api-key':key,'anthropic-version':'2023-06-01','content-type':'application/json'}
    return {'Authorization':'Bearer '+key,'Content-Type':'application/json'}

def usage(provider,u):
    if provider=='claude':
        cached=u.get('cache_read_input_tokens',0); created=u.get('cache_creation_input_tokens',0)
        return {'input':u.get('input_tokens',0)+cached+created,'cached_input':cached,'cache_write_input':created,'output':u.get('output_tokens',0),'reasoning':u.get('output_tokens_details',{}).get('thinking_tokens')}
    if provider=='openai': return {'input':u['input_tokens'],'cached_input':u.get('input_tokens_details',{}).get('cached_tokens',0),'cache_write_input':u.get('input_tokens_details',{}).get('cache_write_tokens',0),'output':u['output_tokens'],'reasoning':u.get('output_tokens_details',{}).get('reasoning_tokens')}
    details = u.get('prompt_tokens_details') or {}
    cached = u.get('prompt_cache_hit_tokens', u.get('cached_tokens', details.get('cached_tokens', 0)))
    return {'input':u['prompt_tokens'],'cached_input':cached,'cache_write_input':0,'output':u['completion_tokens'],'reasoning':(u.get('completion_tokens_details') or {}).get('reasoning_tokens')}

def parse_stream(provider,lines,progress):
    blocks={}; u={}; msg={'role':'assistant','content':'','reasoning_content':''}; calls={}; done=False; stop=None; oid=None; model=None
    for raw in lines:
        if not raw or not raw.startswith('data:'): continue
        payload=raw[5:].strip()
        if payload=='[DONE]': done=True; break
        d=json.loads(payload)
        if d.get('error') or d.get('type')=='error': raise RuntimeError('Provider stream error: '+json.dumps(d)[:1000])
        if provider=='openai':
            if d.get('type') in ('response.completed','response.incomplete'):
                r=d['response']
                if not r.get('usage'): raise RuntimeError('Provider omitted usage')
                return {'native':r['output'],'id':r['id'],'usage':usage(provider,r['usage']),'raw_usage':r['usage'],'stop':r['status'],'incomplete_details':r.get('incomplete_details'),'metadata':{k:r.get(k) for k in ('model','reasoning','service_tier','prompt_cache_options','created_at','completed_at')},'calls':([{'id':x['call_id'],'name':x['name'],'arguments':x['arguments']} for x in r['output'] if x['type']=='function_call'] if r['status']=='completed' else []),'text':'\n'.join(c.get('text','') for x in r['output'] if x['type']=='message' for c in x.get('content',[]) if c.get('type')=='output_text')}
            if d.get('type') in ('response.failed','response.cancelled'): raise RuntimeError('Provider response failed: '+json.dumps(d)[:1000])
        elif provider=='claude':
            t=d.get('type')
            if t=='message_start': u.update(d['message'].get('usage',{})); oid=d['message'].get('id'); model=d['message'].get('model')
            elif t=='content_block_start': blocks[d['index']]=d['content_block']
            elif t=='content_block_delta':
                b=blocks[d['index']]; delta=d['delta']
                for k in ('text','thinking','signature'): 
                    if k in delta: b[k]=b.get(k,'')+delta[k]
                if 'partial_json' in delta: b['_json']=b.get('_json','')+delta['partial_json']
            elif t=='message_delta': u.update(d.get('usage',{})); stop=d.get('delta',{}).get('stop_reason',stop)
            elif t=='message_stop': done=True; break
        else:
            if provider in DESIGN_PROVIDERS:
                if ((oid and d.get('id') and d['id'] != oid)
                        or (model and d.get('model') and d['model'] != model)):
                    raise IntegrityFailure('Chat response identity changed during the stream')
                oid = d.get('id') or oid
                model = d.get('model') or model
            if d.get('usage'): u=d['usage']
            for c in d.get('choices',[]):
                if c.get('index',0)!=0: continue
                stop=c.get('finish_reason') or stop; delta=c.get('delta',{})
                for k in ('content','reasoning_content'): msg[k]+=delta.get(k) or ''
                for f in delta.get('tool_calls') or []:
                    b=calls.setdefault(f['index'],{'id':'','type':'function','function':{'name':'','arguments':''}})
                    if f.get('id'): b['id']=f['id']
                    for k in ('name','arguments'): b['function'][k]+=f.get('function',{}).get(k) or ''
        progress()
    if not done or not u: raise RuntimeError('Incomplete provider stream or missing usage; no partial tools executed')
    if provider=='claude':
        content=[blocks[k] for k in sorted(blocks)]
        for b in content:
            if b['type']=='tool_use' and stop!='max_tokens': b['input']=json.loads(b.pop('_json','{}'))
        # A provider output limit may interrupt tool JSON. Preserve the raw block
        # and exact usage for auditing, but never execute a truncated tool call.
        complete_calls=[] if stop=='max_tokens' else [{'id':b['id'],'name':b['name'],'arguments':json.dumps(b['input'])} for b in content if b['type']=='tool_use']
        return {'id':oid,'metadata':{'model':model},'native':{'role':'assistant','content':content},'usage':usage(provider,u),'raw_usage':u,'stop':stop,'calls':complete_calls,'text':'\n'.join(b.get('text','') for b in content if b['type']=='text')}
    if provider in DESIGN_PROVIDERS:
        if not oid or not model or stop not in ('stop', 'tool_calls', 'length'):
            raise RuntimeError('Chat response omitted identity or a supported finish reason')
        if stop == 'tool_calls':
            ids = [item['id'] for item in calls.values()]
            if not ids or not all(ids) or len(set(ids)) != len(ids):
                raise RuntimeError('Chat response has missing or duplicate tool call IDs')
            for item in calls.values():
                if not item['function']['name'] or not isinstance(json.loads(item['function']['arguments']), dict):
                    raise RuntimeError('Chat response has invalid tool call arguments')
            msg['tool_calls'] = [calls[i] for i in sorted(calls)]
        elif stop == 'stop' and calls:
            raise RuntimeError('Chat response returned tool calls without a tool-calling finish reason')
        normalized_stop = {'stop':'completed','tool_calls':'tool_use','length':'max_tokens'}[stop]
        return {'native':msg,'id':oid,'metadata':{'model':model,'finish_reason':stop},
                'usage':usage(provider,u),'raw_usage':u,'stop':normalized_stop,
                'calls':[{'id':b['id'],'name':b['function']['name'],'arguments':b['function']['arguments']}
                         for b in msg.get('tool_calls',[])],'text':msg['content']}
    if calls: msg['tool_calls']=[calls[i] for i in sorted(calls)]
    return {'native':msg,'usage':usage(provider,u),'raw_usage':u,'stop':stop,'calls':[{'id':b['id'],'name':b['function']['name'],'arguments':b['function']['arguments']} for b in msg.get('tool_calls',[])],'text':msg['content']}

def _http_child(pipe,provider,base,key,path,body,stream):
    try:
        with requests.post(base+path,headers=headers(provider,key),json=body,stream=stream,timeout=(20,180),allow_redirects=False) as r:
            r.encoding='utf-8'
            if not 200 <= r.status_code < 300:
                pipe.send(('error',{'status':r.status_code,'message':r.text[:1500]})); return
            if not stream: pipe.send(('result',r.json())); return
            last=[0.]
            def progress():
                if time.monotonic()-last[0]>2: pipe.send(('progress',{})); last[0]=time.monotonic()
            result=parse_stream(provider,r.iter_lines(decode_unicode=True),progress)
            pipe.send(('result',result))
    except IntegrityFailure as e: pipe.send(('integrity', str(e)))
    except Exception as e: pipe.send(('error',{'status':0,'message':str(e)[:1500]}))
    finally: pipe.close()

class ProviderError(Exception):
    def __init__(self,status,message): super().__init__(message); self.status=status

def request(provider,key,path,body,deadline,cancel,stream=True,tick=lambda:None):
    base = BASES[provider]
    ctx=multiprocessing.get_context('spawn'); parent,child=ctx.Pipe()
    proc=ctx.Process(target=_http_child,args=(child,provider,base,key,path,body,stream),daemon=True); proc.start(); child.close()
    try:
        last_tick=0.
        while True:
            if cancel.is_set(): raise Cancelled('Cancelled by operator')
            if time.monotonic()>=deadline: raise BudgetStop('Stage time limit reached during API request')
            if time.monotonic()-last_tick>=2:
                tick();last_tick=time.monotonic()
            if parent.poll(.25):
                kind,data=parent.recv()
                if kind=='result': return data
                if kind=='error': raise ProviderError(data['status'],data['message'])
                if kind=='integrity': raise IntegrityFailure(data)
                tick()
            elif not proc.is_alive(): raise ProviderError(0,'API worker ended without a complete response')
    finally:
        if proc.is_alive(): proc.terminate()
        proc.join(3)
        if proc.is_alive(): proc.kill(); proc.join()
        parent.close()

class Adapter:
    def __init__(self,provider,model,key,instructions,prompt,tools,reasoning='high',thinking='adaptive'):
        self.provider=provider; self.model=model; self.key=key; self.instructions=instructions; self.reasoning=reasoning; self.thinking=thinking
        self.tools=tools; self.history=([{'role':'developer','content':instructions}] if provider=='openai' else [])+[{'role':'user','content':prompt}]
    def payload(self,maximum):
        p=self.provider
        if p=='openai': return '/responses',{'model':self.model,'service_tier':'default','input':self.history,'tools':[dict(type='function',name=t['name'],description=t['description'],parameters=t['parameters'],strict=False) for t in self.tools],'reasoning':{'effort':self.reasoning},'prompt_cache_options':{'mode':'implicit','ttl':'30m'},'store':False,'include':['reasoning.encrypted_content'],'max_output_tokens':maximum,'stream':True}
        if p=='claude':
            # Cache the growing tool conversation, not only the static system prefix.
            # One hour survives lengthy CAD jobs/thinking without dropping history.
            cache={'type':'ephemeral','ttl':'1h'}
            b={'model':self.model,'cache_control':dict(cache),'system':[{'type':'text','text':self.instructions,'cache_control':dict(cache)}],'messages':self.history,'tools':[dict(name=t['name'],description=t['description'],input_schema=t['parameters']) for t in self.tools],'max_tokens':maximum,'stream':True}
            if self.thinking=='adaptive': b.update(thinking={'type':'adaptive'},output_config={'effort':self.reasoning})
            elif self.thinking=='enabled': b['thinking']={'type':'enabled','budget_tokens':min(maximum-128,max(1024,maximum//2))}
            return '/messages',b
        if p in DESIGN_PROVIDERS:
            return CHAT_PATH, {
                'model':self.model,'messages':[{'role':'system','content':self.instructions}]+self.history,
                'tools':[{'type':'function','function':t} for t in self.tools],
                chat_output_parameter(self.model):maximum,'stream':True,'stream_options':{'include_usage':True},
                **thinking_parameters(p, self.reasoning),
            }
        return '/chat/completions',{'model':self.model,'messages':[{'role':'system','content':self.instructions}]+self.history,'tools':[{'type':'function','function':t} for t in self.tools],'reasoning_effort':self.reasoning,'max_tokens':maximum,'stream':True,'stream_options':{'include_usage':True}}
    def count(self,deadline,cancel):
        path,b=self.payload(256)
        if self.provider in DESIGN_PROVIDERS:
            return input_reserve(b),'byte_upper_reserve'
        try:
            if self.provider=='openai':
                b={k:v for k,v in b.items() if k in ('model','instructions','input','tools','reasoning')}
                r=request(self.provider,self.key,'/responses/input_tokens',b,deadline,cancel,False)
                return int(r['input_tokens'])+128,'provider_count'
            if self.provider=='claude':
                b={k:v for k,v in b.items() if k in ('model','system','messages','tools','thinking')}
                r=request(self.provider,self.key,'/messages/count_tokens',b,deadline,cancel,False)
                return int(r['input_tokens'])+128,'provider_count'
            b={'model':self.model,'messages':b['messages']}
            r=request(self.provider,self.key,'/tokenizers/estimate-token-count',b,deadline,cancel,False)
            return int(r.get('data',r)['total_tokens'])+len(json.dumps(self.tools).encode())+512,'provider_estimate_plus_tool_reserve'
        except ProviderError as e:
            if e.status not in (400,404,405,422): raise
            # No hidden inference to count tokens. A deliberately conservative fallback.
            return self.conservative_count(),'byte_upper_reserve'
    def conservative_count(self):
        def clean(x):
            if isinstance(x,dict):
                if x.get('type') in ('input_image','image_url','image'): return 'X'*16384
                return {k:clean(v) for k,v in x.items()}
            if isinstance(x,list): return [clean(v) for v in x]
            return x
        return len(json.dumps(clean([self.instructions,self.history,self.tools]),ensure_ascii=False).encode())+2048
    def accept(self,r):
        if self.provider=='openai': self.history.extend(r['native'])
        else: self.history.append(r['native'])
    def results(self,results):
        if self.provider=='claude':
            content=[]
            for cid,result in results:
                blocks=[{'type':'text','text':json.dumps({k:v for k,v in result.items() if k!='image'})}]
                if 'image' in result: blocks.append({'type':'image','source':{'type':'base64','media_type':result['mime'],'data':result['image']}})
                content.append({'type':'tool_result','tool_use_id':cid,'content':blocks})
            self.history.append({'role':'user','content':content}); return
        images=[]
        for cid,result in results:
            txt=json.dumps({k:v for k,v in result.items() if k!='image'})
            if self.provider=='openai': self.history.append({'type':'function_call_output','call_id':cid,'output':txt})
            else: self.history.append({'role':'tool','tool_call_id':cid,'content':txt})
            if 'image' in result:
                uri='data:'+result['mime']+';base64,'+result['image']
                images.append({'type':'input_image','image_url':uri} if self.provider=='openai' else {'type':'image_url','image_url':{'url':uri}})
        if images: self.history.append({'role':'user','content':images})
