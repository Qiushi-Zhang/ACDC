"""Source/schema/binding checks only: no CAD, submission fixture or model call."""
from pathlib import Path
import ast,json,sys
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
sys.path.insert(0,str(P/'vendor/release044/evaluator/engine'))
from mechascent.release import verify
from typed_schemas import documents
from typed_registry import public,VERSION
from registry import CRITERIA
import jsonschema

def check():
    parsed=0
    for path in P.rglob('*.py'):
        if '__pycache__' in path.parts:continue
        ast.parse(path.read_text(),filename=str(path));parsed+=1
    schemas=documents()
    for name,schema in schemas.items():
        jsonschema.Draft202012Validator.check_schema(schema)
        for folder in ('packet','designer_packet'):
            assert json.loads((P/folder/name.replace('.json','.schema.json')).read_text())==schema
    assert VERSION=='mechascent-typed-170-v1'
    bearing=schemas['rotational_support.json']['properties']['bearings']['items']
    assert 'geometry_model' in bearing['required']
    assert bearing['properties']['geometry_model']['const']=='plain_cylindrical_annuli'
    assert schemas['submission_contract.json']['properties']['version']['const']==VERSION
    assert schemas['design_manifest.json']['properties']['submission_version']['const']==VERSION
    # Field-specific descriptions must not leak through reused schema objects.
    connection=schemas['structural_interfaces.json']['properties']['connections']['items']['properties']
    assert 'description' not in connection['fit_ids']
    operation=schemas['assembly_plan.json']['properties']['operations']['items']['properties']
    assert 'description' not in operation['tool_tip_path']
    assert 'description' in operation['translation_path']
    for folder in ('packet','designer_packet'):
        assert json.loads((P/folder/'typed_registry.json').read_text())==public()
        assert (P/folder/'ASSEMBLY_BEARING158.txt').read_bytes()==(P/'ASSEMBLY_BEARING158.txt').read_bytes()
        assert 'ASSEMBLY_BEARING158.txt' in (P/folder/'task.txt').read_text()
        assert 'EXCEPT' in (P/folder/'task.txt').read_text()
        assert 'mechascent-typed-129-v1' not in (P/folder/'STRICT_TYPED_CONTRACT129.txt').read_text()
    assert len(CRITERIA)==17 and abs(sum(c['weight'] for c in CRITERIA.values())-100)<1e-9
    e=P/'vendor/release044/evaluator/engine'
    assert 'assembly_context=(ctx,state),completed=completed' in (e/'adapters.py').read_text()
    assert 'from bearing_proxy import validate_all' in (e/'typed_contract.py').read_text()
    assert 'from bearing_proxy import measure_pair' in (e/'bearing_support.py').read_text()
    for name in ('body_scope.py','model_topology.py','bearing_interfaces.py'):
        text=(e.parent/'fem'/name).read_text()
        assert VERSION in text and 'mechascent-typed-129-v1' not in text
    for name in ('sweep.py','prismatic_cover.py','body_distance.py','bearing_proxy.py'):
        text=(e/name).read_text()
        assert all(token not in text for token in ('previous_test',"'plan.json'",'"plan.json"','deps311','import fcl','submissions/D0','bs1_in'))
    for folder in ('packet','designer_packet'):
        assert (P/folder/'OPERATING_JOINTS170.txt').read_bytes()==(P/'OPERATING_JOINTS170.txt').read_bytes()
        assert 'OPERATING_JOINTS170.txt' in (P/folder/'task.txt').read_text()
    assert 'operating_kinematics.json' in schemas
    assert schemas['operating_kinematics.json']['additionalProperties'] is False
    assert 'operating_kinematics.json' in (P/'mechascent/experiment.py').read_text()
    from registry import METHODS
    assert METHODS['operating_kinematics']['handler']=='operating_kinematics170:evaluate'
    assert METHODS['joint_realization']['handler']=='joint_realization170:evaluate'
    assert 'joint_realization' in (e/'fem_adapter.py').read_text()
    release=verify()
    return dict(status='PASS_STATIC_ONLY',parsed_python_files=parsed,schemas=len(schemas),
        criteria=17,points=sum(c['weight'] for c in CRITERIA.values()),release=release,
        submission_evaluations=0,cad_queries=0,model_calls=0,
        limitation='Syntax/schema/source consistency only. Fresh Claude integration and actual CAD inspection pending.')

if __name__=='__main__':print(json.dumps(check(),indent=2))
