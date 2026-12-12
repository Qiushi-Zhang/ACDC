"""Shared pipeline adapter; independent of other criterion outcomes."""
from common import ROOT,command,read

def execute(source,run):
    command([ROOT/'bearing_support_check.py',source,run/'nominal_bearing_support'],
            run/'nominal_bearing_support.log',timeout=600,cad=True)
    result=read(run/'nominal_bearing_support/result.json')
    result['evidence_files']=['nominal_bearing_support/result.json',
                            'nominal_bearing_support/measurements.json',
                            'nominal_bearing_support/provenance.json']
    return result
