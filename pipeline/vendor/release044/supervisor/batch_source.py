"""One sourcing batch owned by the existing evaluator conversation.

No model dispatch here. Trusted retrieval owns bytes; the evaluator proposes
quotes; original fact validators replay them; the CAD consumer owns credit.
"""
import json,time
from pathlib import Path
from .loop import digest,canonical
from .catalog_evidence import prepare_problem,validate_facts
from .source_product import write_product,inspect_product
from .source_retrieval import RetrievalUnavailable

POLICY='bounded-unverified-sourcing-zero-v1'

class Batch:
    def __init__(self,entries,collector,root,deadline):
        self.entries=entries;self.collector=collector;self.root=Path(root)
        self.deadline=deadline;self.problems={};self.primary={};self.receipts=[];self.attempts=[];self.closed=False
        self.ids=[digest(e) for e in entries]
        if len(set(self.ids))!=len(self.ids):raise ValueError('Duplicate source selections')
    def collect(self):
        if self.attempts:return self.opening()
        for key,entry in zip(self.ids,self.entries):
            if time.monotonic()>=self.deadline:raise TimeoutError('Sourcing batch deadline')
            try:bundle_path=self.collector.acquire(entry['request'],entry['fields'],self.deadline)
            except (TimeoutError,ConnectionError,RetrievalUnavailable) as exc:
                self.attempts.append(dict(id=key,status='RETRIEVAL_UNAVAILABLE',reason=str(exc)))
                continue
            # Binding/parsing/integrity errors deliberately propagate; never policy-zero them.
            bundle=json.loads(bundle_path.read_text());snaps=[]
            if bundle['request']!=entry['request'] or bundle['origin']!='independent_retrieval':raise ValueError('Source retrieval binding changed')
            for snap in bundle['snapshots']:
                p=(bundle_path.parent/snap['file']).resolve()
                if not p.is_relative_to(bundle_path.parent.resolve()):raise ValueError('Source path escapes bundle')
                snaps.append(dict(snap,text=p.read_text(),file='sources/'+snap['snapshot_id']+'.txt'))
            problem=prepare_problem(entry['request'],snaps,bundle['receipts'],entry['context'])
            self.problems[key]=problem
            if hasattr(self.collector,'source_body'):
                source=self.collector.source_body(bundle_path)
                from .primary_product import extract
                if extract(entry['request'],source['raw'],source['receipt']) is not None:self.primary[key]=source
            for receipt in bundle['receipts']:
                if receipt not in self.receipts:self.receipts.append(receipt)
            self.attempts.append(dict(id=key,status='RETRIEVED',problem_sha256=digest(problem)))
        self.root.mkdir(parents=True,exist_ok=True)
        (self.root/'batch_inputs.json').write_text(canonical(dict(entries=self.entries,attempts=self.attempts,problems=self.problems,receipts=self.receipts))+'\n')
        return self.opening()
    def opening(self):
        return dict(status='SOURCE_BATCH_READY',nested_agent_calls=0,items=[dict(id=k,request=e['request'],target_fields=e['fields'],unit_ids=e['unit_ids'],retrieved=k in self.problems) for k,e in zip(self.ids,self.entries)],attempts=self.attempts,instruction='Read source_batch_page for each retrieved item. Submit all items together using submit_catalog_facts. Missing facts remain absent. Code validates every quote, exact identity and numeric claim; unverified sourcing earns zero only for affected units.')
    def page(self,key,start,limit):
        p=self.problems[key];text='\n\n'.join(s['text'] for s in p['snapshots'])
        from .primary_product import extract
        primary=self.primary.get(key)
        primary_facts=extract(p['request'],primary['raw'],primary['receipt']) if primary else None
        return dict(id=key,instruction='Prevalidated primary DOM facts below are automatically adopted. Do not resubmit their normalized quotes; submit an empty facts list unless adding verbatim snapshot facts.',request=p['request'],verified_primary=dict(facts=primary_facts['facts'],raw_body_sha256=primary_facts['raw_body_sha256']) if primary_facts else None,snapshots=[dict(snapshot_id=s['snapshot_id'],text=s['text'][start:start+limit],total_characters=len(s['text'])) for s in p['snapshots']],start=start)
    def publish(self,rows):
        if self.closed:raise ValueError('Source batch already finalized')
        if len(rows)!=len(self.ids) or {r['id'] for r in rows}!=set(self.ids):raise ValueError('Exactly one result for every source selection required')
        proposals={r['id']:r for r in rows};validated={}
        for key,problem in self.problems.items():
            v=validate_facts(problem,proposals[key]['facts'])
            if v['rejected_facts'] or v['conflicting_fields']:raise ValueError('Unsupported or conflicting source facts: '+canonical(dict(id=key,rejected=v['rejected_facts'],conflicts=v['conflicting_fields'])))
            validated[key]=v
        for key in set(self.ids)-set(self.problems):
            f=proposals[key]['facts']
            if f['identity_verified'] or f['facts']:raise ValueError('Cannot claim facts for an unread source')
        products=[]
        for key,problem in self.problems.items():
            product=write_product(problem,[],self.receipts,self.root,primary_source=self.primary.get(key),proposals=[proposals[key]['facts']])
            facts,binding=inspect_product(problem['request'],product,self.root,self.receipts)
            if binding['contextual_identity']:products.append(product)
        record=dict(products=products);receipt_record=dict(records=self.receipts)
        (self.root/'catalog.json').write_text(canonical(record)+'\n')
        (self.root/'receipts.json').write_text(canonical(receipt_record)+'\n')
        policy=dict(id=POLICY,entries=self.entries,attempts=self.attempts,proposals=rows,validated=validated,
                    meaning='Remaining source gaps fail sourcing only; not proof the product is fake or unavailable')
        (self.root/'batch_policy.json').write_text(canonical(policy)+'\n')
        from hashlib import sha256
        complete=dict(status='COMPLETE',**{k+'_sha256':sha256((self.root/(k+'.json')).read_bytes()).hexdigest() for k in ('catalog','receipts','batch_policy')})
        (self.root/'complete.json').write_text(canonical(complete)+'\n');self.closed=True
        return dict(status='SOURCE_BATCH_PUBLISHED',products=len(products),nested_agent_calls=0,policy_id=POLICY)
