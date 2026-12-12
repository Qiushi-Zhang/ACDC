"""Non-CAD revalidation before any catalog helper or engineering execution."""
import sys
from pathlib import Path
from common import write
from submission_contract import check
from invalid_submission import report
if __name__=='__main__':
    source,record,output=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    result=check(source,require_attachments=True,require_completeness=True)
    write(record,result)
    if not result['format_valid']:
        output.mkdir(parents=True,exist_ok=False)
        report(source,output,result,'hybrid-v1.3.28')
