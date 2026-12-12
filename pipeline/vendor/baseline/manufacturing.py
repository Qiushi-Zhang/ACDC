"""Sequential pinned slicing, cached only by complete exact input/code/profile key."""
import time
from pathlib import Path
import trimesh
from common import ROOT,read,write,command,finding

def evaluate(run,man):
    s=run/'slicing';s.mkdir(exist_ok=True);prep=[];jobs=[]
    for r in man['instances']:
        if r['material']!='PLA':continue
        id=r['instance_id'];src=run/'cad/parts'/f'{id}.stl';mesh=trimesh.load(src,force='mesh');translation=-mesh.bounds[0];mesh.apply_translation(translation);target=s/f'{id}.stl';mesh.export(target)
        prep.append(dict(instance_id=id,input_stl=str(src),normalized_stl=str(target),initial_translation_mm=translation.tolist(),initial_rotation=None))
        try:job=command([ROOT/'helpers/slice_part.py',target,s/id],s/f'{id}.log',timeout=105)
        except Exception as e:
            job={'instance_id':id,'error':str(e)}
            if not (s/id/'slice_summary.json').exists():write(s/id/'slice_summary.json',{'slicing_succeeded':False,'zero_generated_support':False,'returncode':None,'error':str(e),'profile_sha256':{}})
        jobs.append(job)
    write(s/'preparation.json',prep);write(s/'batch_summary.json',jobs)
    command([ROOT/'manufacturing_layers.py',run],s/'layer_audit.log',timeout=1200)
    # Bounded diagnostics only. A preview failure cannot rewrite an MF verdict.
    try:
        command([ROOT/'manufacturing_feedback.py',run],s/'support_feedback.log',timeout=90)
    except Exception as error:
        output=run/'manufacturing_feedback';output.mkdir(exist_ok=True)
        # Never advertise partial/stale previews after an interrupted generator.
        write(output/'index.json',dict(version='support-location-feedback-v2',parts=[],scores_modified=False,
              status='UNAVAILABLE',error=str(error)))
        (output/'index.md').write_text('Support-location preview unavailable: '+str(error)+'\n')
    return read(run/'manufacturing_result.json')
