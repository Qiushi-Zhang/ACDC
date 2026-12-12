"""Bounded Codex fallback only when automatic carrier cannot decide strength."""
import shutil
from pathlib import Path
from common import ROOT,read,write,sha

def verify_cache(stage,source,run):
    stage=Path(stage);request=read(stage/'request.json');hashes=request['input_hashes']
    for key in ['design_manifest.json','structural_interfaces.json','rotational_support.json','bom.csv','assembly_plan.json']:
        if key not in hashes or sha(source/key)!=hashes[key]:raise ValueError('Interpretation input hash mismatch: '+key)
    if sha(source/'assembly.step')!=read(stage/'inputs/analysis_setup.json')['input_step_sha256']:raise ValueError('Interpreted assembly source changed')
    parts={p['instance_id']:p for p in read(run/'cad/inventory.json')['parts']}
    for f in (stage/'inputs/parts').glob('*.json'):
        if read(f)!=parts[f.stem]:raise ValueError('Interpreted face inventory changed '+f.name)
    for f in (stage/'inputs').rglob('*'):
        if f.is_file()and sha(f)!=hashes[str(f.relative_to(stage/'inputs'))]:raise ValueError('Interpretation evidence mutated')
    usage=read(stage/'usage.json')
    if any(c.get('model')not in (None,'gpt-6-astra')or(c.get('effort')or c.get('reasoning_effort'))not in (None,'high')for c in usage['contexts']):raise ValueError('Wrong interpreter model')
    return stage/'workspace/component_mapping.json'

def prepare(stage,source,run):
    stage=Path(stage).resolve();stage.mkdir(parents=True,exist_ok=False);inp=stage/'inputs';(inp/'parts').mkdir(parents=True)
    for f in ['design_manifest.json','structural_interfaces.json','rotational_support.json','bom.csv','assembly_plan.json']:shutil.copy2(source/f,inp/f)
    for f in ['kinematics.json','analysis_setup.json','torque_result.json']:shutil.copy2(run/f,inp/f)
    for f in ['fast_fem_protocol.md','materials.json']:
        if (ROOT/'rules'/f).exists():shutil.copy2(ROOT/'rules'/f,inp/f)
    man=read(source/'design_manifest.json');ids={r['instance_id']for r in man['instances']if r['material']=='PLA'};inventory=read(run/'cad/inventory.json')
    for p in inventory['parts']:
        if p['instance_id']in ids:
            write(inp/'parts'/f"{p['instance_id']}.json",p);shutil.copy2(run/'cad/parts'/f"{p['instance_id']}.step",inp/'parts'/f"{p['instance_id']}.step")
    write(inp/'inventory_compact.json',{'parts':[{k:v for k,v in p.items()if k!='faces'}for p in inventory['parts']]})
    prompt=(ROOT/'rules/component_interpretation_prompt.txt').read_text().replace('OUTPUT_OCCURRENCE',man['output_instance_id']);(stage/'prompt.txt').write_text(prompt);return prompt

def resolve(source,run,stage=None,allow_call=False):
    if stage is None:
        if not allow_call:raise ValueError('Necessary component interpretation required; run with --allow-interpretation or supply --fem-interpretation cache')
        stage=run/'component_interpretation';prompt=prepare(stage,source,run)
        from agent import call
        call(stage,prompt)
    return verify_cache(Path(stage),source,run)
