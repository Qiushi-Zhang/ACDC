"""Read-only known-design tool integration; not a new design/FEM evaluation."""
import sys,time,json
from pathlib import Path
from mechascent.config import read
from mechascent.files import tree,write,digest
from mechascent.cad_information import dispatch
from mechascent.information import supported_gaps

source,report,out=map(Path,sys.argv[1:]);out.mkdir(parents=True,exist_ok=False)
raw=read(report);before=tree(source)
assert supported_gaps(raw)[0]==[],'Known complete result must not request more agent opinions'
man=read(source/'design_manifest.json');names=[p['instance_id'] for p in man['instances']]
actions=[dict(tool='inspect_body',arguments=dict(instance=names[0],face_start=1,face_count=4)),
         dict(tool='inspect_pair',arguments=dict(first=names[0],second=names[1]))]
responses=[]
for i,selected in enumerate(actions):
    result=dispatch(source,out/str(i),selected,raw,{},time.monotonic()+60)
    assert result['status']=='MEASURED',result
    assert result['binding']['inputs']==before and result['binding']['prior_report_sha256']==digest(raw)
    responses.append(result)
assert tree(source)==before
write(out/'result.json',dict(status='PASS',responses=responses,source_unchanged=True,prior_result_sha256=digest(raw),
    paid_calls=0,reran_FEM=False,scope='Current packaged CAD inspection on a known immutable design; not prospective acceptance'))
print(json.dumps(dict(status='PASS',tools=len(responses),paid_calls=0,reran_FEM=False)))
