"""External parallel stage ownership only; no package imports or provider calls."""
from contextlib import contextmanager
import fcntl
import json
from pathlib import Path


def require_parallel_policy(task, experiment):
    policy = task.get('resource_parallel_policy185', {})
    assert policy.get('authorization') == 185 and policy.get('enabled') is True, 'Parallel decision185 is not enabled'
    assert policy.get('mode') == 'independent-reviewed-loops', 'Unexpected parallel policy'
    assert policy.get('max_parallel_evaluations') == 4, 'Resource-aware parallel admission required'
    assert policy.get('launch_hold') is False, 'Parallel launches are held'
    assert experiment in policy.get('experiments', []), 'Experiment not authorized for parallel scheduling'
    assert task.get('authorization') == 169 and 'STOP' not in task['status'] and 'CANCEL' not in task['status']
    return policy


def verify_orchestration(path, sha):
    checks = json.loads(Path(path).read_text())
    assert checks.get('status') == 'PASS' and checks.get('authorization') == 185, 'Parallel orchestration checks are not accepted'
    expected = {str(Path(__file__).resolve()), str(Path(__file__).with_name('prepare_iteration_parallel.py').resolve()), str(Path(__file__).with_name('launch_iteration_parallel.py').resolve()), str(Path(__file__).with_name('evaluation_lease185.py').resolve()), str(Path(__file__).with_name('admission185.py').resolve())}
    assert expected <= set(checks.get('artifact_hashes', {})), 'Missing orchestration binding'
    for name, digest in checks['artifact_hashes'].items():
        assert sha(name) == digest, 'Parallel orchestration artifact changed: ' + name
    return checks


@contextmanager
def experiment_lock(batch, experiment):
    assert type(experiment) is int and 207 <= experiment <= 210
    directory = Path(batch) / 'parallel_locks'
    directory.mkdir(exist_ok=True)
    with (directory / (str(experiment) + '.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


@contextmanager
def startup_claim(batch, preparation, output):
    # Compatibility with an old launcher: an old lifetime launch.lock refuses
    # all new claims. New launchers hold this lock only for the durable claim.
    with (Path(batch) / 'launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert not (Path(preparation) / 'startup_status.json').exists() and not Path(output).exists(), 'Duplicate scheduled stage refused'
        yield
