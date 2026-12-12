"""Describe checked motion coverage without changing any verdict."""
def describe(result, motions, remaining, stopped):
    return dict(result,
                reason='Submitted motion checks stopped after a measured counterexample' if stopped else 'All submitted occurrence paths measured',
                checked_operations=[r['operation'] for r in motions if r.get('operation')],
                unchecked_operations=list(remaining),complete_motion_coverage=not remaining)
