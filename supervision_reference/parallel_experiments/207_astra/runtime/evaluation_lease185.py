"""Experiment-local scheduling entry; bind these bytes in each NEW launcher."""
from pathlib import Path
import hashlib
import importlib.util
P=Path(__file__).with_name('admission185.py')
assert hashlib.sha256(P.read_bytes()).hexdigest()=='cb86a2db4520c275d71f482b9b8d754013dc722e92d7581f4606ed8f4dbfe878', 'Resource runtime changed'
spec=importlib.util.spec_from_file_location('own_resource_admission185',P)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
OWNER=207
def serial_evaluation(original,batch,receipt,cancel,cancelled_error):
    return m.parallel_evaluation(original,batch,receipt,cancel,cancelled_error,owner=OWNER)
def bounded_diagnostic(cmd,batch,receipt,cancel,cancelled_error,*,log_path,timeout=240):
    return m.bounded_diagnostic(cmd,batch,receipt,cancel,cancelled_error,owner=OWNER,log_path=log_path,timeout=timeout)
