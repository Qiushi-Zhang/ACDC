"""Conjunction of nominal assembly operations with explicit incomplete coverage.

A measured collision in a required operation disproves the submitted trajectory;
unresolved other operations do not erase that witness or certify coverage.
This does not establish an alternative assembly path or a stress result.
"""
from outcomes import answer,unavailable

def summarize(required,results):
    ids=[r.get('operation') for r in results]
    if len(set(required))!=len(required) or len(set(ids))!=len(ids) or not set(ids)<=set(required):
        return unavailable('EXECUTION_ERROR','assembly_translation',{'reason':'Duplicate or unexpected operation result','operations':results})
    valid_categories={'ENGINEERING','PIPELINE_GAP','EXECUTION_ERROR','SUBMISSION_ERROR'}
    if any(r.get('category') not in valid_categories or
           (r['category']=='ENGINEERING' and r.get('verdict') not in ('YES','NO')) or
           (r['category']!='ENGINEERING' and r.get('verdict') is not None) for r in results):
        return unavailable('EXECUTION_ERROR','assembly_translation',{'reason':'Malformed operation outcome','operations':results})
    missing=[k for k in required if k not in ids]
    unresolved=[r for r in results if r['verdict'] is None]
    failures=[r['operation'] for r in results if r['verdict']=='NO']
    evidence=dict(operations=results,coverage_complete=not missing and not unresolved,
      missing_operations=missing,unresolved_operations=[dict(operation=r['operation'],category=r['category']) for r in unresolved],
      demonstrated_failures=failures,
      scope='Submitted nominal trajectory only. A necessary-operation failure is decisive; incomplete coverage remains explicit. No alternative path, retention or FEM inference.')
    if failures:return answer('NO','assembly_translation',evidence)
    if missing or unresolved:
        categories={r['category'] for r in unresolved}
        category=next((c for c in ['EXECUTION_ERROR','SUBMISSION_ERROR','PIPELINE_GAP'] if c in categories),'PIPELINE_GAP')
        return unavailable(category,'assembly_translation',evidence)
    return answer('YES','assembly_translation',evidence)
