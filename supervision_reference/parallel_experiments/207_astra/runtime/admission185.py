"""External resource admission185. No evaluator, source, provider or score edits.

New jobs share the legacy bridge lock; unchanged old jobs take it exclusively.
The only global exclusive lock is the brief admission transaction. Each owner
has its own lifetime lock. Kernel locks, not PID guesses, identify reservations.
Callable arguments and subprocess commands are never written to receipts.
"""
import contextlib
import datetime
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import time

GIB = 1024 ** 3
OWNERS = (207, 208, 209, 210)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp.' + str(os.getpid()))
    tmp.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n')
    tmp.replace(path)


def memory_available():
    rows = dict((x.split(':', 1)[0], x.split(':', 1)[1].strip())
                for x in Path('/proc/meminfo').read_text().splitlines())
    return int(rows['MemAvailable'].split()[0]) * 1024


def can_admit(available, reserved, requested, active_count, headroom=2 * GIB):
    # Deliberately conservative: do not count swap, and reserve the full ceiling
    # in addition to currently occupied memory. Never infer safety from low RSS.
    return active_count < 4 and available >= headroom + reserved + requested


def try_lock(handle, shared=False):
    try:
        fcntl.flock(handle, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def live_reservations(root, exclude):
    active = []
    for owner in OWNERS:
        if owner == exclude:
            continue
        with (root / (str(owner) + '.lock')).open('a') as probe:
            if try_lock(probe):
                continue  # stale file after exit is not a reservation
            path = root / (str(owner) + '.json')
            if path.exists():
                row = json.loads(path.read_text())
                if row.get('status') == 'EVALUATING':
                    if row.get('reserved_bytes') not in (2 * GIB, 8 * GIB):
                        raise RuntimeError('Invalid active resource reservation')
                    active.append(row)
    return active


@contextlib.contextmanager
def admission(batch, owner, receipt, cancel, cancelled_error, *, diagnostic=False,
              available_reader=memory_available):
    if type(owner) is not int or owner not in OWNERS:
        raise ValueError('Unknown experiment owner')
    batch = Path(batch).resolve()
    root = batch / 'resource_admission185'
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    requested = (2 if diagnostic else 8) * GIB
    row = dict(schema='resource-admission185-v1', experiment=owner,
               status='QUEUED', queued_at=now(), reserved_bytes=requested,
               profile='bounded_ungraded_diagnostic_2GiB' if diagnostic else 'numerical_8GiB',
               max_parallel_jobs=4, queue_outside_evaluator_deadline=True,
               legacy_exclusive_jobs_unchanged=True, final_score_authorized=False)

    def save():
        write(receipt, row)

    save()
    entered = False
    owns_lock = False
    try:
        with (root / (str(owner) + '.lock')).open('a') as own:
            while not try_lock(own):
                if cancel.wait(.1):
                    raise cancelled_error('Cancelled waiting for own numerical slot')
            owns_lock = True
            with (root / 'admission.lock').open('a') as transaction:
                fcntl.flock(transaction, fcntl.LOCK_EX)
                write(root / (str(owner) + '.json'), row)
            with (batch / 'evaluation.lock').open('a') as bridge:
                while True:
                    if cancel.is_set():
                        raise cancelled_error('Cancelled waiting for numerical resources')
                    reason = 'MEMORY_CAPACITY'
                    with (root / 'admission.lock').open('a') as transaction:
                        fcntl.flock(transaction, fcntl.LOCK_EX)
                        active = live_reservations(root, owner)
                        available = available_reader()
                        reserved = sum(r['reserved_bytes'] for r in active)
                        if can_admit(available, reserved, requested, len(active)):
                            if try_lock(bridge, shared=True):
                                row.update(status='EVALUATING', entered_at=now(),
                                           queue_wait_seconds=time.monotonic()-started,
                                           admission_available_bytes=available,
                                           other_reserved_bytes=reserved,
                                           other_active_experiments=[r['experiment'] for r in active])
                                write(root / (str(owner) + '.json'), row)
                                entered = True
                                save()
                                break
                            reason = 'LEGACY_EXCLUSIVE_JOB'
                    if row.get('wait_reason') != reason:
                        row['wait_reason'] = reason
                        save()
                    cancel.wait(.1)
                if cancel.is_set():
                    raise cancelled_error('Cancelled before numerical dispatch')
                call_started = time.monotonic()
                try:
                    yield row
                finally:
                    row['underlying_call_seconds'] = time.monotonic() - call_started
                row.update(status='FINISHED', finished_at=now())
    except BaseException as exc:
        row.update(status='STOPPED', error_type=type(exc).__name__, finished_at=now())
        raise
    finally:
        if not entered:
            row['queue_wait_seconds'] = time.monotonic() - started
        # Resource ownership already ended on context exit. This file is only a
        # receipt: probes ignore it unless a current kernel lock is also held.
        if owns_lock:
            # Do not overwrite a new owner's state after releasing its lock.
            # A newly admitted call writes its own state under admission.lock.
            pass
        save()


def parallel_evaluation(original, batch, receipt, cancel, cancelled_error, *, owner):
    """8 GiB numerical profile; existing sandbox/clock/integrity remain mandatory."""
    def wrapped(*args, **kwargs):
        with admission(batch, owner, receipt, cancel, cancelled_error):
            return original(*args, **kwargs)
    return wrapped


def bounded_diagnostic(cmd, batch, receipt, cancel, cancelled_error, *, owner,
                       log_path, timeout=240):
    """Only ungraded, no-API native inspection. Enforce 2 GiB address-space cap.

    Caller retains exact source/input checks and binds this helper and command
    construction in its own new launcher. All numerical verdicts still require
    normal 8 GiB selective evaluation/review. No API or designer work may use it.
    """
    if not 0 < timeout <= 600:
        raise ValueError('Ungraded diagnostic timeout out of range')
    cmd = [str(x) for x in cmd]
    if not cmd or Path(cmd[0]).name != 'bwrap' or '--unshare-net' not in cmd:
        raise ValueError('Diagnostic must retain network-disabled bubblewrap')
    for arg in cmd:
        if arg.startswith('--as=') and arg != '--as=' + str(2 * GIB):
            raise ValueError('Remove or reduce conflicting inner address-space cap')
    with admission(batch, owner, receipt, cancel, cancelled_error, diagnostic=True):
        with Path(log_path).open('x') as log:
            proc = subprocess.Popen(['/usr/bin/prlimit', '--as=' + str(2 * GIB), '--'] + cmd,
                                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            deadline = time.monotonic() + timeout
            try:
                while proc.poll() is None:
                    if cancel.is_set():
                        raise cancelled_error('Cancelled bounded diagnostic')
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError('Bounded diagnostic deadline exceeded')
                    try:
                        proc.wait(timeout=min(.1, remaining))
                    except subprocess.TimeoutExpired:
                        pass
                return proc.returncode
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
