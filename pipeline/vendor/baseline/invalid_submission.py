"""Deterministic policy zero for an invalid package; no geometry or helper work."""
from common import ROOT,WEIGHTS,write,sha

def report(source,run,validation,version):
    assert validation['format_valid'] is False and validation['errors']
    reason='Invalid submission format; score 0 by submission policy. Engineering verdict is unavailable, not a physical failure.'
    provenance={'source':str(source),'original_source':str(source),'input_hashes':{p.name:sha(p) for p in source.iterdir() if p.is_file() and not p.is_symlink()},'code_hashes':{str(p.relative_to(ROOT)):sha(p) for folder in [ROOT,ROOT/'helpers',ROOT/'rules'] for p in folder.glob('*') if p.is_file()},'prior_evaluation_results_used':False}
    write(run/'provenance.json',provenance)
    result=dict(pipeline_version=version,scoring_version='weights-20261117-mass4-diameter4-height4',score=0,scoped_feasible=False,engineering_verdict=None,score_kind='invalid_submission_run_policy',measurements={},timings={},provenance=provenance,decision_complete=True,full_diagnostic_coverage=False,certification_gaps=[],diagnostics={'submission':validation},criteria=[dict(id=k,status='FAIL',score_contribution=0,finding_code='benchmark_rejection',reason=reason) for k in WEIGHTS],limitations=['No engineering assessment: submission references are invalid. Earlier admission did not catch this error; original admission evidence is preserved.'])
    write(run/'eval_result.json',result)
    text=reason+'\n\nSubmission errors:\n'+'\n'.join('- '+e for e in validation['errors'])+'\n\nNo owner IDs were inferred or repaired. Use exact rigid_groups keys in bearing owner_group fields.\n'
    (run/'evaluation_report.md').write_text('# Invalid submission — policy zero\n\n'+text)
    (run/'feedback.txt').write_text(text+'\nSubmission format:\n'+(ROOT/'SUBMISSION_FORMAT.txt').read_text())
    return result
