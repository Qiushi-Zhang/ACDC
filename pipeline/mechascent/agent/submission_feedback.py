"""Concise submission-policy feedback; never an engineering diagnosis."""
import json
from .common import now, write_json


def brief_error(error):
    # jsonschema's full string repeats the schema and the submitted document.
    if hasattr(error, 'absolute_path') and hasattr(error, 'message'):
        path = '.'.join(map(str, error.absolute_path)) or 'document'
        text = path + ': ' + error.message
    else:
        text = str(error)
    return ' '.join(text.split())[:1800]


def record_check(stage, accepted, error=None, final=False):
    record = dict(accepted=bool(accepted), final=bool(final), checked_at=now(),
                  engineering_verdict=None)
    if error is not None:
        record['reason'] = brief_error(error)
    # Host-side records are outside the designer's writable workspace. Retain
    # every attempt, and replace the latest record even after a successful retry.
    with (stage/'submission_checks.jsonl').open('a') as stream:
        stream.write(json.dumps(record) + '\n')
    write_json(stage/'last_submission_check.json', record)
    return record


def incomplete_report(output, designer_stage, designer_state, version, weights):
    reason = 'No final accepted submission; score 0 under the incomplete-submission policy.'
    lines = [reason]
    details = dict(designer_status=designer_state.get('status'), engineering_verdict=None)
    if designer_state.get('error'):
        details['stop_reason'] = brief_error(designer_state['error'])
        lines.append('Session ended: ' + details['stop_reason'])
    record_file = designer_stage/'last_submission_check.json'
    if record_file.is_file():
        record = json.loads(record_file.read_text())
        details['last_submission_check'] = record
        if record.get('accepted') is False:
            lines.append('Last submission check rejected: ' + brief_error(record.get('reason', 'unspecified format error')))
        elif record.get('accepted') is True and record.get('final') is False:
            lines.append('The last accepted snapshot was provisional, not final.')
    lines.append('Engineering criteria were not evaluated.')
    result = dict(pipeline_version=version, scoring_version='weights-20261117-mass4-diameter4-height4',
                  score=0, scoped_feasible=False, engineering_verdict=None,
                  score_kind='incomplete_design_run_policy', measurements={},
                  diagnostics=dict(submission=details),
                  criteria=[dict(id=key, status='FAIL', score_contribution=0,
                                 finding_code='benchmark_rejection', reason=reason) for key in weights])
    write_json(output/'eval_result.json', result)
    text = '\n\n'.join(lines) + '\n'
    (output/'feedback.txt').write_text(text)
    (output/'evaluation_report.md').write_text('# No accepted complete design\n\n' + text)
    return result
