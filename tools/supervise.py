"""Portable single-attempt supervision around the unchanged 206u207 engine.

No automatic approvals, credential persistence, repairs, or model fallback.
Run with python3 -B. Runtime bundles are external and strictly verified.
"""
import argparse
import datetime
import fcntl
import getpass
import hashlib
import json
import sys
import threading
import time
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
BUNDLE = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def strict_reviews(reviews, read):
    """Additional policy175 gate; old 206u207 gate intentionally remains intact."""
    for review in reviews:
        report = read(review['accepted_report'])
        rows = report.get('score_projection', {}).get('criteria', [])
        require(len(rows) == 17 and all(r.get('fully_resolved') is True for r in rows),
                'Unresolved criterion: hold final total, feedback and next design')
        require(review.get('open_disputes') == [], 'Explicit empty open_disputes required')
        for row in review['criterion_review']:
            require(row.get('cause_classification') in
                    {'VERIFIED', 'DESIGN_FAULT', 'EVALUATOR_BUG_REPAIRED', 'POLICY_DECISION'},
                    'Every criterion needs an evidence-supported cause classification')
            require(bool(row.get('credit_consequence')), 'Explicit credit consequence required')


def immutable(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')
    path.chmod(0o600)


def run_locked(original, root, receipt, cancel):
    """Queue outside the unchanged evaluator's 2400-second deadline."""
    def wrapped(*args, **kwargs):
        from mechascent.files import write
        from mechascent.agent.common import Cancelled
        started = time.monotonic()
        row = dict(status='QUEUED', queued_at=now())
        write(receipt, row)
        try:
          with (root/'evaluation.lock').open('a') as lock:
            while True:
                if cancel.is_set():
                    raise Cancelled('Cancelled while queued')
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    cancel.wait(.25)
            if cancel.is_set():
                raise Cancelled('Cancelled before evaluation')
            row.update(status='EVALUATING', entered_at=now(),
                       queue_wait_seconds=time.monotonic()-started)
            write(receipt, row)
            try:
                result = original(*args, **kwargs)
            except BaseException as exc:
                row.update(status='STOPPED', error_type=type(exc).__name__, finished_at=now())
                write(receipt, row)
                raise
            row.update(status='FINISHED', finished_at=now())
            write(receipt, row)
            return result
        except BaseException as exc:
            row.update(status='STOPPED', error_type=type(exc).__name__, finished_at=now())
            row.setdefault('queue_wait_seconds', time.monotonic()-started)
            write(receipt, row)
            raise
    return wrapped


def configure_endpoint(provider, base):
    from mechascent.agent.providers import configure_designer_endpoint, BASES
    if provider in ('qwen', 'deepseek'):
        configure_designer_endpoint(provider, base)
    else:
        allowed={'openai':{'https://api.openai.com/v1','https://us.api.openai.com/v1','https://eu.api.openai.com/v1'},'claude':{'https://api.anthropic.com/v1'}}
        require(provider in allowed and base.rstrip('/') in allowed[provider], 'Exact official endpoint required')
        BASES[provider]=base.rstrip('/')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['check', 'preflight', 'run', 'final-audit'])
    p.add_argument('--source', type=Path, default=BUNDLE/'pipeline')
    p.add_argument('--manifest', type=Path, default=BUNDLE/'provenance/package_manifest.json')
    p.add_argument('--config', type=Path, required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--campaign', type=Path, required=True)
    p.add_argument('--experiment', type=int, required=True)
    p.add_argument('--history', type=Path, nargs='*', default=[])
    p.add_argument('--designer-base', required=True,
                   help='Exact official provider API base; Qwen uses its account-region compatible-mode URL')
    p.add_argument('--authorization', type=Path,
                   help='Owner-written authorization.json; required only by run')
    p.add_argument('--source-acceptance', type=Path,
                   help='Hash-bound validation and personal-review receipt for a descendant source')
    a = p.parse_args()
    source, root = a.source.resolve(), a.campaign.resolve()
    # No selected source module executes before independent byte verification.
    def safe_sha(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    require(not any(x.is_symlink() for x in source.rglob('*')), 'Symlink in source')
    initial_package = {str(x.relative_to(source)):safe_sha(x) for x in sorted(source.rglob('*')) if x.is_file()}
    require(initial_package == json.loads(a.manifest.read_text()), 'Whole-package manifest mismatch')
    package_digest = hashlib.sha256(json.dumps(initial_package,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    acceptance_bindings = {}
    if package_digest != '2034db2c1529d091fcf7475451e7e6b75e5ac1177125fa27378bf68fefdd1499':
        require(a.source_acceptance is not None, 'A changed source needs separate validated acceptance')
        accepted = json.loads(a.source_acceptance.read_text())
        require(accepted.get('status') == 'PASS' and accepted.get('package_sha256') == package_digest
                and accepted.get('personal_inspection_complete') is True,
                'Descendant source has not been accepted')
        require(bool(accepted.get('evidence_hashes')), 'Missing descendant validation evidence')
        acceptance_bindings = dict(accepted['evidence_hashes'])
        acceptance_bindings[str(a.source_acceptance.resolve())] = safe_sha(a.source_acceptance)
        for target, h in acceptance_bindings.items():
            require(Path(target).is_absolute() and safe_sha(target) == h, 'Changed validation evidence')
    sys.path.insert(0, str(source))
    from mechascent.files import tree, digest, sha, write
    from mechascent.config import load, read
    from mechascent.release import verify
    from mechascent.review_gate import load_history, configuration_identity
    from mechascent.runtime import load as runtime_load, doctor
    from mechascent.agent.providers import configure_designer_endpoint
    require(root != BUNDLE and BUNDLE not in root.parents and root != source and source not in root.parents,
            'Keep private campaign data outside the exported source directories')
    package = tree(source)
    require(package == read(a.manifest), 'Whole-package manifest mismatch')
    release = verify()
    cfg = load(a.config)
    require(cfg['revisions'] == 4, 'Exactly five attempts D0-D4 required')
    require(cfg['designer']['provider'] in {'openai', 'claude', 'qwen', 'deepseek'}, 'Unsupported designer provider')
    require(cfg['designer']['seconds'] == cfg['evaluator']['seconds'] == 2400, 'Stage limits changed')
    require(cfg['designer']['memory_gib'] == 10, 'Designer memory changed')
    require((cfg['evaluator']['provider'], cfg['evaluator']['model'], cfg['evaluator']['reasoning']) ==
            ('openai', 'gpt-6-astra', 'high'), 'Sourcing configuration changed')
    configure_endpoint(cfg['designer']['provider'], a.designer_base)
    history = [str(x.resolve()) for x in a.history]
    records, prior, reviews = load_history(history, a.experiment, cfg,
        read(source/'designer_packet/criteria.json')['criteria'], for_final_audit=a.action == 'final-audit')
    strict_reviews(reviews, read)
    runtime = runtime_load(a.runtime)
    identity = configuration_identity(cfg)
    ledger = root/('ledger-'+cfg['designer']['provider']+'.sqlite3')
    # The historical engine supports exactly two providers per ledger. Keep
    # one persistent ledger per designer provider, with separately allocated
    # OpenAI caps, while sharing the full-evaluation lease across both runs.
    if ledger.exists():
        import sqlite3
        from mechascent.budget import normalize_caps
        with sqlite3.connect(ledger.as_uri()+'?mode=ro', uri=True) as db:
            policy = db.execute('SELECT caps,fault FROM policy WHERE id=1').fetchone()
        require(policy and json.loads(policy[0]) == normalize_caps(cfg['provider_caps_usd']) and not policy[1],
                'Existing ledger policy differs or has an accounting fault')
    summary = dict(status='CHECK_PASS_NO_API', experiment=a.experiment, design='D'+str(len(history)),
                   package_sha256=digest(package), release=release, configuration_identity=identity,
                   reviewed_attempts=len(history), completed_scores=[x['score'] for x in records])
    if a.action == 'check':
        print(json.dumps(summary)); return
    if a.action == 'final-audit':
        root.mkdir(parents=True, exist_ok=True)
        immutable(root/str(a.experiment)/'final_audit.json', dict(summary, status='FIVE_REVIEWS_VERIFIED_NO_DISPATCH'))
        print('FIVE_REVIEWS_VERIFIED_NO_DISPATCH'); return
    root.mkdir(parents=True, exist_ok=True)
    label = 'D'+str(len(history))
    stage = root/str(a.experiment)/label
    stage.parent.mkdir(parents=True, exist_ok=True)
    with (root/(str(a.experiment)+'.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not (stage/'claim.json').exists() and not (stage/'run').exists(), 'Attempt already claimed; never retry it')
        if a.action == 'run':
            require(a.authorization is not None, 'Local owner authorization is required')
            auth = read(a.authorization)
            require(auth.get('approved') is True and auth.get('experiment') == a.experiment
                    and auth.get('total_attempts') == 5 and auth.get('configuration_identity') == identity,
                    'Owner authorization does not match this experiment/configuration')
            require(auth.get('package_sha256') == digest(package)
                    and auth.get('designer_base') == a.designer_base,
                    'Authorization source/endpoint mismatch')
            require(sys.stdin.isatty(), 'Use an interactive terminal for hidden in-memory credential entry')
        # Real native and sandbox preflight. No paid inference.
        preflight = doctor(a.runtime)
        from mechascent.agent import sandbox
        sandbox.SETTINGS = runtime
        stage.mkdir(parents=True, exist_ok=True)
        box = sandbox.Sandbox(stage/('sandbox_preflight_'+uuid.uuid4().hex), time.monotonic()+60,
                              threading.Event(), memory_gib=10, network=False)
        try:
            box.start(); require(box.call('ping', {}).get('ok') is True, 'Sandbox ping failed')
        finally:
            box.close()
        write(stage/'preflight.json', dict(status='PASS', doctor=preflight,
                                          memory_gib=10, network=False, checked_at=now()))
        require(tree(source) == package, 'Source changed during preflight')
        if a.action == 'preflight':
            print('PREFLIGHT_PASS_NO_API'); return
        keys = {}
        try:
            for provider in sorted({cfg['designer']['provider'], 'openai'}):
                keys[provider] = getpass.getpass(provider+' API key (hidden, memory only): ')
                require(bool(keys[provider]), 'Missing credential')
            # Recheck all bindings after credential entry, before any attempt.
            require(tree(source) == package and load(a.config) == cfg, 'Source/config changed')
            require(runtime_load(a.runtime) == runtime, 'Runtime path settings changed')
            for target, h in acceptance_bindings.items():
                require(sha(target) == h, 'Validation acceptance changed before dispatch')
            _, _, reviews = load_history(history, a.experiment, cfg,
                read(source/'designer_packet/criteria.json')['criteria'])
            strict_reviews(reviews, read)
            require(read(a.authorization) == auth, 'Owner authorization changed before dispatch')
            from mechascent.budget import BudgetLedger
            BudgetLedger(ledger, cfg['provider_caps_usd'])  # policy validation before the attempt claim
            plan = dict(summary, status='CLAIMED', started_at=now(), source=str(source),
                        history=history, runtime=runtime, designer_base=a.designer_base, ledger=str(ledger),
                        evidence_hashes=dict(acceptance_bindings, **{str(x.resolve()):sha(x) for x in
                          [a.config, a.runtime, a.manifest, a.authorization, Path(__file__)] + a.history}),
                        api_keys_saved=False, automatic_retry=False)
            immutable(stage/'claim.json', plan)
            import mechascent.experiment as module
            from mechascent.experiment import Experiment
            exp = Experiment(cfg, runtime, stage/'run', ledger, keys)
            module.evaluate_via_runtime = run_locked(module.evaluate_via_runtime, root,
                                                     stage/'evaluation_queue.json', exp.cancel)
            exp.run(supervised=dict(experiment=a.experiment, history=history))
            require(tree(source) == package, 'Source changed during stage')
            write(stage/'terminal.json', dict(status=exp.state['status'], finished_at=now(),
                                             review_request=exp.state.get('review_request')))
            print(json.dumps(dict(status=exp.state['status'], design=label, next_design_dispatched=False)))
        finally:
            keys.clear()


if __name__ == '__main__':
    main()
