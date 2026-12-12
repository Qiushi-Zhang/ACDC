"""Prepare an independently checked evidence envelope, never a review approval.

No CAD execution, model call, changed scoring rule, or feedback release occurs.
Original reports remain byte-preserved. Pure checkpoint/projection arithmetic is
reconstructed to identify the exact input of the existing reported score.
"""
import argparse
import copy
import datetime
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def projection_input(scored, original, engineering, profile, inputs, release):
    """Reproduce existing recovery and projection without changing any points."""
    from mechascent.rss_scoring import recover, project, safe, sha as digest
    from mechascent.review_gate import has_protected

    require(not any(has_protected(x) for x in (scored, original, engineering)),
            'Protected evidence cannot enter ordinary review')
    require(scored.get('release') == original.get('release') == release,
            'Report release differs')
    for report in (scored, original):
        require('input_hashes' not in report or report['input_hashes'] == inputs,
                'Existing report input binding differs')
    expected = copy.deepcopy(original)
    if engineering:
        expected, _ = recover(expected, engineering, profile, inputs, release)
        # record_attempt adds this pointer before its final score projection.
        expected['engine_report'] = scored['engine_report']
    embedded = scored.get('raw_evaluation')
    require(safe(expected) == embedded,
            'Embedded score input cannot be reconstructed from original evidence')
    require(digest(embedded) == scored['score_projection']['raw_report_sha256'],
            'Embedded score input hash differs')
    recalculated = project(expected, profile, engineering)
    require(recalculated['score'] == scored['score'], 'Reported total changed')
    require(recalculated['score_projection']['criteria'] == scored['score_projection']['criteria'],
            'Reported criterion contributions changed')
    return embedded


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan_path = args.plan.resolve()
    plan = read(plan_path)
    require(plan['schema'] == 'supervised-iteration-plan206-v1' and plan['authorization'] == 169,
            'Wrong stage plan')
    source = Path(plan['source'])
    sys.path.insert(0, str(source))
    from mechascent.files import tree, digest, write
    from mechascent.release import verify
    from mechascent.review_gate import load_history, configuration_identity

    require(tree(source) == read(plan['package_manifest']) and digest(tree(source)) == plan['package_sha256'],
            'Stage source changed')
    require(verify() == plan['release'], 'Mechanical release changed')
    for target, expected in plan['artifact_hashes'].items():
        require(sha(target) == expected, 'Pinned stage artifact changed: ' + target)
    config = read(plan['config'])
    profile = read(source / 'designer_packet/criteria.json')
    load_history(plan['history'], plan['experiment'], config, profile['criteria'])
    root = Path(plan['experiment_output']).resolve()
    state = read(root / 'status.json')
    require(state['status'] == 'AWAITING_SUPERVISOR_REVIEW' and not state['feedback_released'],
            'Stage has not reached the review boundary')
    request_path = root / 'review_request.json'
    request = read(request_path)
    label = plan['label']
    require(request['experiment'] == plan['experiment'] and request['design'] == label,
            'Review request identity differs')
    require(request['configuration_identity'] == configuration_identity(config),
            'Review configuration differs')
    record = state['records'][-1]
    require(len(state['records']) == plan['iteration'] + 1 and record['design'] == label,
            'Unexpected stage record population')
    snapshot = Path(request['work_snapshot']).resolve()
    require(snapshot.is_relative_to(root) and str(snapshot) == record['work_snapshot'],
            'Work snapshot is not the current stage')
    require(tree(snapshot) == request['input_hashes'], 'Saved work changed')
    require(request['submitted'] == record['submitted'], 'Submission classification differs')
    paths = [plan_path, root / 'status.json', request_path]

    def own(path):
        target = Path(path).resolve()
        require(target.is_relative_to(root) and target.is_file(), 'Report lies outside the current stage')
        paths.append(target)
        return target

    scored_path = own(request['original_report'])
    require(str(scored_path) == str(Path(record['report']).resolve()), 'Wrong current report')
    require(sha(scored_path) == request['original_report_sha256'], 'Original score report changed')
    scored = read(scored_path)
    original_path = own(scored['score_projection']['raw_report_path'])
    original = read(original_path)
    engineering = read(own(scored['engine_report'])) if scored.get('engine_report') else {}
    embedded = projection_input(scored, original, engineering, profile,
                                request['input_hashes'], plan['release'])
    before = {str(p): sha(p) for p in paths}
    output = args.output.resolve()
    require(not output.exists() and not output.is_relative_to(root) and not output.is_relative_to(source),
            'Output must be new and outside frozen stage/source')
    output.mkdir(parents=True)
    score_input = output / 'score_projection_input.json'
    write(score_input, embedded)
    accepted = copy.deepcopy(scored)
    accepted['input_hashes'] = request['input_hashes']
    accepted['score_projection']['raw_report_path'] = str(score_input)
    accepted['supervisor_evidence_envelope'] = dict(
        schema='review-evidence-envelope206-v1', original_scored_report=str(scored_path),
        original_scored_report_sha256=before[str(scored_path)], original_worker_report=str(original_path),
        original_worker_report_sha256=before[str(original_path)], submitted=request['submitted'],
        scope='Work identity and exact projection input only; not submission acceptance, physical validation, or supervisor approval',
        scores_changed=False, evaluation_replayed=False)
    envelope = output / 'review_evidence_envelope.json'
    write(envelope, accepted)
    for path, expected in before.items():
        require(sha(path) == expected, 'Original evidence changed during review preparation')
    require(tree(snapshot) == request['input_hashes'], 'Work changed during review preparation')
    before.update({str(score_input): sha(score_input), str(envelope): sha(envelope),
                   str(Path(__file__).resolve()): sha(__file__)})
    dossier = dict(status='AWAITING_PERSONAL_SUPERVISOR_REVIEW',
        time=datetime.datetime.now(datetime.timezone.utc).isoformat(), experiment=plan['experiment'],
        design=label, score=accepted['score'], submitted=request['submitted'],
        unresolved=accepted['score_projection']['unresolved_criteria'],
        criteria=accepted['score_projection']['criteria'],
        checking_errors=accepted.get('diagnostics', {}).get('checking_errors', []),
        evidence_envelope=str(envelope), original_report=str(scored_path),
        designer_stage=state['stages'][label], evidence_hashes=before,
        audit_complete=False, personal_inspection_complete=False, diagnosis_complete=False,
        feedback_released=False,
        required_action='Personally inspect all17 criteria and actual CAD/evidence. Diagnose supported general repairs. Only a separate, explicit complete review receipt may release feedback.')
    write(output / 'review_dossier.json', dossier)
    print(json.dumps(dict(status=dossier['status'], dossier=str(output / 'review_dossier.json'),
                          score=dossier['score'], unresolved=len(dossier['unresolved']), feedback_released=False)))


if __name__ == '__main__':
    main()
