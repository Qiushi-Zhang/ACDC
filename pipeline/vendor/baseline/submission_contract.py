"""Read-only mechanism-v2 submission check. Never executes designer code."""
import argparse,json
from pathlib import Path
from common import read,sha,ROOT
from mechanism_contract import validate
from fixture_inputs import validate as validate_fixtures


def check(source,tools_file=None,inventory=None,require_attachments=False,require_completeness=False):
    source=Path(source).resolve();docs={};errors=[]
    names=['structural_interfaces.json','design_manifest.json','rotational_support.json','assembly_plan.json','fit_table.json']
    for name in names:
        file=source/name
        try:
            if file.is_symlink() or not file.is_file() or file.resolve().parent!=source:
                raise ValueError('regular file in the submission directory required')
            docs[name]=read(file)
        except (OSError,ValueError) as error:errors.append(name+': '+str(error))
    step=source/'assembly.step'
    if step.is_symlink() or not step.is_file() or step.resolve().parent!=source:errors.append('assembly.step: regular file in submission directory required')
    if errors:return dict(format_valid=False,errors=errors,requires_additional_adapter=[],engineering_verdict=None)
    if require_completeness:
        from submission_identity import errors as identity_errors
        errors.extend(identity_errors(docs[names[1]],docs[names[2]],docs[names[4]]))
        if errors:return dict(format_valid=False,errors=errors,requires_additional_adapter=[],engineering_verdict=None)
    # Check collection shapes before using body identities for fixture binding.
    result=validate(docs[names[0]],docs[names[1]],docs[names[2]],docs[names[3]],docs[names[4]],sha(step),inventory)
    try:
        instances=docs['design_manifest.json'].get('instances',[]) if isinstance(docs['design_manifest.json'],dict) else []
        ids={r['instance_id'] for r in instances if isinstance(r,dict) and isinstance(r.get('instance_id'),str)} if isinstance(instances,list) else set()
        fixtures=validate_fixtures(source,ids)
        fixture_ids=[r['fixture_id'] for r in fixtures['fixtures']] if fixtures else []
        tools=read(tools_file or ROOT/'rules/tools.json')['tools']
        result=validate(docs[names[0]],docs[names[1]],docs[names[2]],docs[names[3]],docs[names[4]],sha(step),inventory,fixture_ids,set(tools))
    except (OSError,KeyError,TypeError,ValueError) as error:
        result['format_valid']=False;result['errors'].append('Fixture/tool references: '+str(error))
    result.update(contract_version='mechanism-v2',input_hashes={name:sha(source/name) for name in [*names,'assembly.step',
        *(['assembly_fixtures.json','assembly_fixtures.step'] if (source/'assembly_fixtures.json').is_file() and (source/'assembly_fixtures.step').is_file() else [])]})
    if require_attachments:
        from canonical_format import metadata_errors,bearing_owner_errors,VERSION
        from purchase_rows import canonical_errors
        result['representation_contract']=VERSION
        result['errors'].extend(metadata_errors(docs[names[1]],docs[names[2]],docs[names[4]]))
        result['errors'].extend(bearing_owner_errors(docs[names[2]]))
        purchase=source/'purchase_bom.csv'
        try:
            if purchase.is_symlink() or not purchase.is_file():raise ValueError('regular file required')
            result['errors'].extend(canonical_errors(purchase,ids|set(fixture_ids)))
            result['input_hashes']['purchase_bom.csv']=sha(purchase)
        except (OSError,ValueError,TypeError) as error:
            result['errors'].append('purchase_bom.csv: '+str(error))
        from bearing_attachments import validate as attachment_format
        try:result['errors'].extend(attachment_format(docs[names[0]],docs[names[2]],required=True))
        except (KeyError,TypeError,AttributeError):result['errors'].append('bearing_attachments: correct invalid connection/bearing record shapes first')
        result['errors']=list(dict.fromkeys(result['errors']))
        result['format_valid']=not result['errors']
    if require_completeness and result['format_valid']:
        from submission_completeness import assembly_errors,purchase_errors
        result['errors'].extend(assembly_errors(docs[names[1]],docs[names[0]],docs[names[3]]))
        try:
            result['errors'].extend(purchase_errors(source,docs[names[1]],docs[names[2]],docs[names[3]],fixture_ids))
            result['input_hashes']['bom.csv']=sha(source/'bom.csv')
        except (OSError,ValueError,TypeError) as error:result['errors'].append('Purchase completeness: '+str(error))
        result['format_valid']=not result['errors']
        result['completeness_contract']='assembly-purchase-admission-v20'
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('--tools',type=Path)
    parser.add_argument('--geometry-output',type=Path);parser.add_argument('--geometry-seconds',type=float,default=120);parser.add_argument('--inventory',type=Path);parser.add_argument('--require-attachments',action='store_true');parser.add_argument('--require-completeness',action='store_true');args=parser.parse_args()
    result=check(args.source,args.tools,read(args.inventory) if args.inventory else None,args.require_attachments,args.require_completeness)
    if args.geometry_output and result['format_valid']:
        from reference_contract import errors as reference_errors
        result['errors'].extend(reference_errors(read(args.source/'design_manifest.json'),read(args.source/'structural_interfaces.json'),read(args.source/'fit_table.json')))
        result['format_valid']=not result['errors']
        if result['format_valid']:
            from common import command
            output=args.geometry_output.resolve()
            command([ROOT/'geometry_reference_gate.py',args.source,output],output.with_suffix('.log'),max(.01,min(120,args.geometry_seconds)),cad=True)
            measured=read(output);result['geometry_reference_validation']=str(output)
            result['errors'].extend(measured['errors']);result['format_valid']=not result['errors']
    print(json.dumps(result,allow_nan=False));return 0 if result['format_valid'] else 2

if __name__=='__main__':raise SystemExit(main())
