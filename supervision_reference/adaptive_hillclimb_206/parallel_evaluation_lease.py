"""One host numerical evaluation at a time, acquired before evaluator clocks.

External orchestration only. Arguments (which can include keys) are forwarded
unchanged and are never inspected, copied, serialized or logged by this module.
"""
import datetime,fcntl,json,time
from pathlib import Path


def utcnow():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def serial_evaluation(original, batch, receipt, cancel, cancelled_error):
    batch,receipt=Path(batch),Path(receipt)
    def wrapped(*args, **kwargs):
        started=time.monotonic();row=dict(schema='parallel-evaluation-lease170-v1',status='QUEUED',queued_at=utcnow(),max_parallel_evaluations=1,queue_outside_evaluator_deadline=True,outer_controller_elapsed_may_include_queue=True)
        def save():
            receipt.parent.mkdir(parents=True,exist_ok=True)
            temporary=receipt.with_suffix(receipt.suffix+'.tmp')
            temporary.write_text(json.dumps(row,indent=2,sort_keys=True)+'\n');temporary.replace(receipt)
        save()
        acquired=False
        try:
            with (batch/'evaluation.lock').open('a') as lock:
                while True:
                    if cancel.is_set():raise cancelled_error('Cancelled while waiting for evaluation resource')
                    try:
                        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);acquired=True;break
                    except BlockingIOError:cancel.wait(.25)
                if cancel.is_set():raise cancelled_error('Cancelled before evaluation dispatch')
                row.update(status='EVALUATING',entered_at=utcnow(),queue_wait_seconds=time.monotonic()-started);save()
                call_started=time.monotonic()
                try:result=original(*args,**kwargs)
                finally:row['underlying_call_seconds']=time.monotonic()-call_started
                row.update(status='FINISHED',finished_at=utcnow());save()
                return result
        except BaseException as exc:
            row.update(status='STOPPED',error_type=type(exc).__name__,finished_at=utcnow())
            if not acquired:row['queue_wait_seconds']=time.monotonic()-started
            save()
            raise
    return wrapped
