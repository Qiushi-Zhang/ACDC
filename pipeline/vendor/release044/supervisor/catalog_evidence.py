"""An active, one-call catalog evidence tool with independent transcript checks.

It interprets independently retrieved snapshots, not designer-supplied prose.
The result is source facts, never a score, engineering answer or CAD mutation.
"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'evaluator/engine'))
from catalog_transcript import decode
from catalog_context_binding import PROMPT_SHA256
from .loop import Candidate,Gap,Tool,canonical,digest
from .fact_grounding import explicit_fact


FIELDS=['bore','od','width','diameter','length','head_diameter','head_height','unit_mass_g',
        'selected_variant','drive_size','bearing_type','material']
def _obj(props):return dict(type='object',properties=props,required=list(props),additionalProperties=False)
SCHEMA=_obj(dict(identity_verified={'type':'boolean'},selected_variant={'type':'string'},
    facts=dict(type='array',items=_obj(dict(dimension={'type':'string','enum':FIELDS},
        value={'type':['number','string','null']},quote={'type':'string','description':
        'Include sufficient verbatim context for the exact requested stock identifier and explicit field label or construction. Do not mix other stock identifiers. Missing explicit evidence must remain absent.'},
        snapshot_id={'type':'string'}))),notes={'type':'string'}))


def validate_fact_shape(parsed):
    """Small dependency-free validator for this fixed fact schema in CAD workers.

    The native tool schema remains published above. This function handles only
    that fixed object, not arbitrary JSON Schema supplied by an agent.
    """
    import math
    if not isinstance(parsed,dict) or set(parsed)!={'identity_verified','selected_variant','facts','notes'}:raise ValueError('Invalid source fact object keys')
    if type(parsed['identity_verified']) is not bool or not isinstance(parsed['selected_variant'],str) or not isinstance(parsed['notes'],str) or not isinstance(parsed['facts'],list):raise ValueError('Invalid source fact object types')
    for fact in parsed['facts']:
        if not isinstance(fact,dict) or set(fact)!={'dimension','value','quote','snapshot_id'}:raise ValueError('Invalid source field keys')
        if fact['dimension'] not in FIELDS or not isinstance(fact['quote'],str) or not isinstance(fact['snapshot_id'],str):raise ValueError('Invalid source field types')
        value=fact['value']
        if value is not None and not isinstance(value,str) and (type(value) not in (int,float) or not math.isfinite(value)):raise ValueError('Invalid source field scalar')


def prepare_problem(request,snapshots,receipts,selection_context=None):
    """Validate trusted retrieval provenance before text can trigger a paid call."""
    if not snapshots:raise ValueError('No source evidence; retrieval is needed before interpretation')
    if len({s['snapshot_id'] for s in snapshots})!=len(snapshots):raise ValueError('Ambiguous duplicate snapshots')
    for snap in snapshots:
        if sha256(snap['text'].encode()).hexdigest()!=snap['snapshot_id']:
            raise ValueError('Full snapshot text/hash mismatch; create a separately bound excerpt')
        if snap['source_url']!=request['source_url']:raise ValueError('Different requested source')
        if not any(r.get('source_url')==request['source_url'] and r.get('status')=='FETCHED' and
                   r.get('text_sha256')==snap['snapshot_id'] for r in receipts):
            raise ValueError('Independent retrieval receipt missing')
        rel=Path(snap['file'])
        if rel.is_absolute() or '..' in rel.parts:raise ValueError('Snapshot path escapes bundle')
    problem=dict(request=deepcopy(request),snapshots=deepcopy(snapshots),
                 selection_context=deepcopy(selection_context or {}),response_schema=SCHEMA)
    if len(canonical(problem).encode())>110000:raise ValueError('Source needs an independently bound relevant excerpt')
    return problem


def validate_exchange(problem,raw):
    exchange=raw['exchange']
    repairs=[]
    system,context,parsed=decode(exchange['request'],exchange['response'],exchange['receipt'],repairs)
    if sha256(system.encode()).hexdigest()!=PROMPT_SHA256 or context!=problem:
        raise ValueError('Extractor instruction or evidence binding changed')
    result=validate_facts(problem,parsed)
    result.update(exchange_sha256=digest(exchange),receipt=deepcopy(exchange['receipt']),format_normalizations=repairs)
    return result


def validate_facts(problem,parsed):
    """Validate one native evaluator proposal against retrieved bytes, without a nested model."""
    repairs=[]
    validate_fact_shape(parsed)
    accepted=[];rejected=[];snapshots={s['snapshot_id']:s for s in problem['snapshots']}
    # A short dimension quote may omit the SKU while lying wholly inside a
    # separately source-verified stock identity quote. Bind the exact enclosing
    # text deterministically; do not append words or repair invented quotes.
    identity_contexts=[]
    for fact in parsed['facts']:
        snap=snapshots.get(fact['snapshot_id'])
        if (fact['dimension']=='selected_variant' and snap is not None and fact['quote'] and
            fact['quote'] in snap['text'] and explicit_fact(problem['request'],fact)[0]):
            identity_contexts.append(fact)
    for fact in parsed['facts']:
        snap=snapshots.get(fact['snapshot_id'])
        if snap is None or not fact['quote'] or fact['quote'] not in snap['text']:
            rejected.append(dict(fact=fact,reason='Quote absent from independently retrieved snapshot'))
            continue
        certified,reason=explicit_fact(problem['request'],fact)
        context_quote=None
        if not certified and fact['dimension']!='selected_variant':
            contexts={f['quote'] for f in identity_contexts if f['snapshot_id']==fact['snapshot_id'] and
                      f['quote'].count(fact['quote'])==1}
            if len(contexts)==1:
                enclosing=next(iter(contexts))
                certified,reason=explicit_fact(problem['request'],dict(fact,quote=enclosing))
                if certified:context_quote=enclosing
        if not certified:
            rejected.append(dict(fact=fact,reason=reason));continue
        certificate=deepcopy(fact)
        if context_quote is not None:certificate['identity_context_quote']=context_quote
        accepted.append(certificate)
    values={};conflicts=[]
    for fact in accepted:
        field=fact['dimension'];value=fact['value']
        if field in values and values[field]!=value:conflicts.append(field)
        values[field]=value
    for field in set(conflicts):values.pop(field,None)
    identity=(parsed['identity_verified'] is True and bool(parsed['selected_variant'].strip()) and
              any(f['dimension']=='selected_variant' for f in accepted) and 'selected_variant' not in conflicts)
    return dict(schema='active-catalog-evidence-v1',identity_verified=identity,
        selected_variant=parsed['selected_variant'],source_url=problem['request']['source_url'],
        sku=problem['request']['sku'],facts=values if identity else {},accepted_quotes=accepted,
        rejected_facts=rejected,conflicting_fields=sorted(set(conflicts)),notes=parsed['notes'],
        format_normalizations=repairs,
        proposal_sha256=digest(parsed),
        engineering_verdict=None,scope='Explicit stock-quote facts only; measured CAD matching and purchasing policy remain separate')


class CatalogEvidenceTool:
    version='catalog-evidence-3'
    def __init__(self,transport,problems):
        self.transport=transport;self.problems=deepcopy(problems)
    def _problem(self,args):
        problem=self.problems[args['problem_sha256']]
        if digest(problem)!=args['problem_sha256']:raise ValueError('Evidence input changed')
        return problem
    def execute(self,gap,args,deadline):
        problem=self._problem(args)
        request_id=digest([self.version,gap.key,args])
        return self.transport.call('catalog_extract',args['model'],problem,request_id,deadline,max_output=4096,effort='medium')
    def validate(self,gap,args,raw):
        value=validate_exchange(self._problem(args),raw)
        if value['receipt']['requested_model']!=args['model']:raise ValueError('Unrequested extractor')
        return value
    def tool(self):
        return Tool(self.version,frozenset({'catalog_source_interpretation'}),self.execute,self.validate,agentic=True)
    def gap(self,problem,model):
        key=digest(problem)
        if self.problems.get(key)!=problem:raise ValueError('Register source evidence first')
        candidate=Candidate('catalog_extract',self.version,dict(problem_sha256=key,model=model),('catalog',),True)
        return Gap('catalog_source_interpretation',problem['request']['item_id'],
                   dict(source_url=problem['request']['source_url'],evidence_sha256=key),(candidate,))
