"""Standalone source-fact acquisition scope, not a full mechanical evaluation.

The deterministic adapter runs first. Only a remaining field with an explicit
source cue is offered for one bounded interpretation call. An absent fact is
not sent repeatedly to different models. All accepted evidence is rechecked
and only the catalog-fact job is reevaluated after acquisition.
"""
from copy import deepcopy
import re
from .catalog_evidence import CatalogEvidenceTool,FIELDS
from .fact_grounding import explicit_fact,MATERIALS,BEARINGS,LABELS
from .loop import Candidate,Gap,Journal,Supervisor,Tool,digest


def deterministic_facts(problem):
    request=problem['request'];facts=[]
    for snap in problem['snapshots']:
        for quote in re.split(r'\n\s*\n',snap['text']):
            if not quote.strip():continue
            candidates=[('selected_variant',None)]+[('material',v) for v in MATERIALS]+[('bearing_type',v) for v in BEARINGS]
            numbers={float(n) for n in re.findall(r'(?<![\w.-])\d+(?:\.\d+)?(?![\w.-])',quote)}
            for field in LABELS:
                candidates.extend((field,n) for n in numbers|{n*25.4 for n in numbers})
            for field,value in candidates:
                fact=dict(dimension=field,value=value,quote=quote,snapshot_id=snap['snapshot_id'])
                if explicit_fact(request,fact)[0]:facts.append(fact)
    return dict(schema='explicit-source-facts-v1',facts=facts,problem_sha256=digest(problem),agentic=False)


def combine(records):
    values={};conflicts=set();identity=False
    for record in records:
        for fact in record.get('facts',[]):
            field=fact['dimension'];value=fact['value']
            if field=='selected_variant':identity=True
            if field in values and values[field]!=value:conflicts.add(field)
            values[field]=value
    for field in conflicts:values.pop(field,None)
    return (values if identity else {}),sorted(conflicts)


def actionable(problem,missing):
    text='\n'.join(s['text'] for s in problem['snapshots'])
    # This is a call-eligibility check, never a fact or engineering decision.
    cues=dict(LABELS,selected_variant=re.escape(problem['request']['sku']),
              material='|'.join(MATERIALS.values()),bearing_type='|'.join(BEARINGS.values()))
    return any(re.search(cues[field],text,re.I) for field in missing)


def run_scope(problem,fields,model,transport,journal,binding,deadline,allow_agentic=True,primary_source=None):
    fields=tuple(sorted(set(fields)))
    if not fields or set(fields)-set(FIELDS):raise ValueError('Exact supported target fields required')
    key=digest(problem);extractor=CatalogEvidenceTool(transport,{key:problem})
    def programmatic():
        result=deterministic_facts(problem)
        if primary_source is not None:
            from .primary_product import extract
            primary=extract(problem['request'],primary_source['raw'],primary_source['receipt'])
            if primary is not None:result['facts'].extend(primary['facts'])
        return result
    def deterministic_execute(gap,args,end):return programmatic()
    def deterministic_validate(gap,args,raw):
        expected=programmatic()
        if expected!=raw:raise ValueError('Programmatic source evidence changed')
        return raw
    program=Tool('explicit-source-primary-1' if primary_source is not None else 'explicit-source-1',frozenset({'catalog_source_interpretation'}),deterministic_execute,deterministic_validate)
    args=dict(problem_sha256=key)
    if primary_source is not None:
        from hashlib import sha256
        args['primary_body_sha256']=sha256(primary_source['raw']).hexdigest()
        args['primary_receipt_sha256']=digest(primary_source['receipt'])
    deterministic=Candidate('explicit_source',program.version,args,('catalog',),True)
    calls=[]
    def evaluate(evidence,affected):
        if affected not in (None,(),('catalog',)):raise ValueError('Unexpected affected job')
        calls.append(affected)
        records=[]
        for value in evidence.values():
            if value.get('schema')=='explicit-source-facts-v1':records.append(value)
            elif value.get('schema')=='active-catalog-evidence-v1' and value['identity_verified']:
                records.append(dict(facts=[f for f in value['accepted_quotes'] if f['dimension'] not in value['conflicting_fields']]))
        values,conflicts=combine(records);missing=set(fields)-set(values)
        report=dict(criteria=[dict(id=f,status='DECIDED' if f in values else 'UNRESOLVED',
            verdict='YES' if f in values else None,basis='VERIFIED_EVIDENCE' if f in values else None,
            value=values.get(f)) for f in fields],unresolved_subchecks=sorted(missing),conflicting_fields=conflicts)
        base=extractor.gap(problem,model)
        candidates=[deterministic]
        cue_problem=problem
        if primary_source is not None:
            from .primary_product import extract
            primary=extract(problem['request'],primary_source['raw'],primary_source['receipt'])
            if primary is not None:cue_problem=dict(problem,snapshots=[dict(text='\n'.join(b['text'] for b in primary['primary_blocks']))])
        if allow_agentic and actionable(cue_problem,missing):candidates.extend(base.candidates)
        gap=Gap(base.kind,base.subject,base.evidence,tuple(candidates))
        return report,[gap] if missing else []
    sup=Supervisor({'explicit_source':program,'catalog_extract':extractor.tool()},None,Journal(journal),fields,
                   max_actions=4,max_agent_calls=1,max_calls_per_gap=1)
    result=sup.run(binding,evaluate,deadline)
    result.update(scope='source_fact_acquisition_only',mechanical_evaluation_complete=False,
                  affected_job_calls=calls,problem_sha256=key)
    return result


def validated_exchanges(problem,model,journal,binding):
    """Export only this exact scope's independently revalidated native exchange."""
    extractor=CatalogEvidenceTool(None,{digest(problem):problem})
    gap=extractor.gap(problem,model);candidate=gap.candidates[0]
    record=Journal(journal).get(digest([digest(binding),gap.key,candidate.key]))
    if record is None or record['status']!='VALIDATED':return []
    raw=record['payload']['raw']
    if extractor.validate(gap,candidate.arguments,raw)!=record['payload']['validated']:
        raise ValueError('Saved scope exchange changed')
    return [raw]
