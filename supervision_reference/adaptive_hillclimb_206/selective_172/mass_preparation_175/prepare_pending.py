"""Prepare non-launchable mass-only dossiers from immutable actual 208/210 inputs.

Only trusted schema compilation and hash/protocol checks run here. No CAD,
evaluator, provider, credential, ledger mutation, scoring or approval operation.
Root supplies genuine existing invalidation/scope receipts; this helper never
creates a compatibility approval or accepted package validation receipt.
"""
import argparse
import copy
import datetime
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
N = HERE.parents[1]
W = N.parent
T = W.parents[1] / 'outputs/mechascent_v2/zero_shot_supervisor_20261125/adaptive_hillclimb_206'
P = W / 'RSS-pre-exp-supervised-206-p'
OLD = W / 'RSS-pre-exp-supervised-206-n'
RUNTIME = HERE.parent / 'runtime_v3'
PINNED_PACKAGE = '2166d7fa8287cd2c86d509113c2fa266b7f2b56411690fe99a23034234ab76e1'
PINNED_OLD = '9503dfbca7a03f0949e57bcdc8d700000f89ffe5e1e28ac39555b5e862094f24'
PINNED_RUNTIME_CHECKS = 'b07056181166b41e713dcfe563097c813e27d13c1e9903b87d0386be859ed3b9'
PENDING_SCHEMA = 'selective-runtime-pending-material175-v1'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def tree(path):
    root = Path(path)
    require(root.is_dir(), 'Missing input/package directory')
    require(not any(p.is_symlink() for p in root.rglob('*')), 'Symlink refused')
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob('*')) if p.is_file()}


def write_new(path, obj):
    with Path(path).open('x') as f:
        f.write(json.dumps(obj, indent=2, allow_nan=False) + '\n')


def verify_artifact(path, expected):
    require(sha(path) == expected, 'Artifact changed: ' + str(path))
    return True


def candidate_config(original, release_sha256):
    result = copy.deepcopy(original)
    result['release_sha256'] = release_sha256
    return result


def prepare(experiment):
    require(experiment in (208, 210), 'Only the two root-reviewed actual mass scopes are admitted')
    out = T / f'reviews/{experiment}/D0/mass_preparation175'
    require(not out.exists(), 'Pending dossier already exists; never overwrite or duplicate')
    # Standard-library verification before importing candidate or runtime code.
    source_before, old_before = tree(P), tree(OLD)
    require(digest(source_before) == PINNED_PACKAGE and digest(old_before) == PINNED_OLD, 'Frozen source binding differs')
    verify_artifact(RUNTIME / 'checks.json', PINNED_RUNTIME_CHECKS)
    protocol_checks = read(RUNTIME / 'checks.json')
    require(protocol_checks['status'] == 'PASS_PROTOCOL_ONLY', 'Unexpected runtime validation status')
    for path, expected in protocol_checks['implementation_sha256'].items():
        verify_artifact(path, expected)
    parents = read(RUNTIME / 'parent_manifest.json')
    # Parent manifest is kept as evidence; its structure is checked by the
    # already-bound protocol checks, while every imported parent is pinned here.
    parent_files = [HERE.parent / n for n in ('protocol.py', 'protocol_v2.py', 'protocol_v3_proposal.py')]
    parent_before = {str(p): sha(p) for p in parent_files}
    prep = T / f'preparation/{experiment}/D0'
    stage_path = prep / 'plan.json'
    stage = read(stage_path)
    require(stage['package_sha256'] == PINNED_OLD and Path(stage['source']) == OLD, 'Original stage source differs')
    for path, expected in stage['artifact_hashes'].items():
        verify_artifact(path, expected)
    run = T / f'experiments/{experiment}/D0'
    request_path = run / 'review_request.json'
    request = read(request_path)
    require(request['experiment'] == experiment and request['design'] == 'D0' and request['total_attempts'] == 5, 'Wrong own-run boundary')
    require(read(run / 'status.json')['status'] == 'AWAITING_SUPERVISOR_REVIEW', 'Original review not pending')
    source = Path(request['work_snapshot'])
    require(source.is_relative_to(run / 'submissions/D0'), 'Submission outside original own run')
    before = tree(source)
    require(before == request['input_hashes'], 'Original submission changed')
    prior_path = Path(request['original_report'])
    verify_artifact(prior_path, request['original_report_sha256'])
    prior = read(prior_path)
    engineering_path = run / 'evaluations/D0/engineering_report.json'
    engineering = read(engineering_path)
    mass = T / f'reviews/{experiment}/D0/mass_scope175'
    audit_path, scope_path = mass / 'invalidation_audit.json', mass / 'scope_receipt.json'
    audit, scope = read(audit_path), read(scope_path)
    old_binding = audit['old_binding']
    require(old_binding['package_sha256'] == PINNED_OLD and old_binding['input_hashes'] == before, 'Root audit original binding differs')
    require(audit['scope']['review_request_sha256'] == sha(request_path), 'Root audit belongs to another request')
    require(audit['scope']['configuration_identity'] == request['configuration_identity'], 'Root audit configuration differs')
    require(engineering['binding']['inputs'] == before and engineering['binding']['release'] == old_binding['release'], 'Engineering source/input mismatch')
    root_receipts_before = {str(p): sha(p) for p in sorted(mass.glob('*.json'))}
    original_artifacts = {str(p): sha(p) for p in [stage_path, request_path, prior_path, engineering_path, run/'evaluations/D0/result.json', run/'evaluations/D0/engine_state.json', Path(stage['config']), Path(stage['runtime'])]}
    oldcfg = read(stage['config'])
    # These imports do not activate FreeCAD/bootstrap or execute designer code.
    sys.path[:0] = [str(RUNTIME), str(P), str(P/'vendor/release044/evaluator/engine'), str(P/'vendor/baseline')]
    from mechascent.release import verify
    from mechascent.review_gate import configuration_identity
    from compiler import compile_submission
    from protocol_v3 import select_plan, select_jobs, ProtocolError
    from selective_worker import validate_reuse
    binding = verify()
    new_binding = dict(package_sha256=PINNED_PACKAGE, release=binding, input_hashes=before)
    profile_path = P / 'designer_packet/criteria.json'
    profile = read(profile_path)
    require(sha(profile_path) == sha(OLD/'designer_packet/criteria.json'), 'Criterion contract changed')
    compiled = compile_submission(source, 'benchmark')
    require(compiled['status'] == 'READY', 'Original JSON/schema compile not ready')
    require(not any(name in sys.modules for name in ('FreeCAD', 'Part', 'Mesh', 'bootstrap')), 'Native activation outside preparation scope')
    # All imported compiler/package dependencies must be byte-identical to the
    # original source except release.lock, which is data verified above.
    compiler_modules = {}
    for module in list(sys.modules.values()):
        file = getattr(module, '__file__', None)
        if file and Path(file).resolve().is_relative_to(P):
            path = Path(file).resolve(); relative = path.relative_to(P)
            require(path.suffix == '.py' and (OLD/relative).is_file() and sha(path) == sha(OLD/relative), 'Compiler dependency differs from original: '+str(relative))
            compiler_modules[str(path)] = sha(path)
    arithmetic_path = N/'revision_p/mass_membership_checks.json'
    arithmetic = read(arithmetic_path)
    check_binding = arithmetic['bindings'][str(experiment)]
    require(arithmetic['status'] == 'PASS_TARGETED_ARITHMETIC_ONLY' and arithmetic['package_sha256'] == PINNED_PACKAGE, 'Unexpected arithmetic-check scope')
    require(check_binding['submission'] == str(source) and check_binding['input_hashes'] == before, 'Arithmetic checks use other inputs')
    require(check_binding['engineering'] == str(engineering_path) and check_binding['engineering_sha256'] == sha(engineering_path), 'Arithmetic engineering binding differs')
    require(check_binding['compiled_jobs_sha256'] == digest(compiled['jobs']), 'Trusted JSON compiled jobs differ from bound prior checks')
    finding = audit['criteria'][0]
    require(len(audit['criteria']) == 1 and finding['id'] == 'SO-MASS', 'Mass-only scope required')
    evidence = {row['path']: row['sha256'] for row in finding['evidence'].values()}
    evidence.update({str(audit_path):sha(audit_path),str(scope_path):sha(scope_path)})
    attribution = dict(decisions=[171,172], criteria=[dict(id='SO-MASS', classification=finding['classification'], reason=finding['reason'], producer_methods=finding['producer_methods'], evidence_hashes=evidence)])
    selective = select_plan(prior, profile, attribution, old_binding, new_binding, audit, scope, verify_artifact, ['SO-MASS'])
    manifest = select_jobs(selective, compiled['jobs'], engineering)
    require(manifest['selected_jobs'] == ['metrics'], 'Unexpected mass producer population')
    config = candidate_config(oldcfg, binding['source_sha256'])
    require(configuration_identity(config) == configuration_identity(oldcfg) == request['configuration_identity'], 'Configuration identity changed')
    require(config['evaluator']['seconds'] == 2400 and config['evaluator']['model'] == 'gpt-6-astra' and config['evaluator']['reasoning'] == 'high', 'Evaluator limits/model changed')
    ledger = Path(stage['ledger']).resolve()
    require(ledger == T.parent/'api_spend.sqlite' and ledger.is_file(), 'Original shared ledger path differs')
    # Only metadata is observed: no credential queries, row mutation or spend
    # claim. The ledger is mutable and is bound by its original absolute path.
    with sqlite3.connect(ledger.as_uri()+'?mode=ro', uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        columns = [row[1] for row in db.execute('PRAGMA table_info(calls)')]
        require('actual' in columns and 'reserved' in columns, 'Unknown shared ledger schema')
    ledger_binding = dict(path=str(ledger), original_plan=str(stage_path), original_plan_sha256=sha(stage_path), mode='ro', query_only=True, columns=columns, ledger_file_hash_pinned=False, reason='Shared ledger is mutable; exact original path retained. No cost or settlement claim is made by this preparation.')
    compatibility = dict(schema='selective-prerequisite-review172-v1', status='PENDING_ROOT_DEPENDENCY_REVIEW', plan_sha256=selective['plan_sha256'], old_binding=old_binding, new_binding=new_binding, compiled_sha256=manifest['compiled_sha256'], selected_jobs=manifest['selected_jobs'], reused_jobs=manifest['reused_jobs'], prior_engineering_sha256=manifest['prior_engineering_sha256'], retained_criterion_sha256={k:selective['prior_criterion_sha256'][k] for k in selective['retained_criteria']}, personal_dependency_review_complete=False, invalidated_reused_jobs=None, invalidated_retained_criteria=None, reason='Pending explicit root review of each reused prerequisite and retained criterion; no compatibility finding is asserted here.', evidence_hashes={str(audit_path):sha(audit_path),str(mass/'independent_mass_diagnosis.json'):sha(mass/'independent_mass_diagnosis.json')}, final_score_approval_allowed=False, feedback_release_allowed=False)
    try:
        validate_reuse(selective, manifest, compatibility, verify_artifact)
    except ProtocolError as exc:
        require('Reuse not established' in str(exc), 'Unexpected pending-worksheet refusal')
        worksheet_refusal = str(exc)
    else:
        raise ValueError('Pending compatibility worksheet unexpectedly admitted')
    # Claim only the new preparation directory, after read-only checks. It is
    # deliberately not the runtime output or runner claim path.
    out.mkdir()
    paths = dict(prior_compiled=out/'compiled_original_jobs.json',config=out/'candidate_config.json',runtime=out/'runtime_unchanged.json')
    write_new(paths['prior_compiled'], compiled)
    write_new(paths['config'], config)
    paths['runtime'].write_bytes(Path(stage['runtime']).read_bytes())
    write_new(out/'selective_plan.json', selective)
    write_new(out/'job_selection_manifest.json', manifest)
    write_new(out/'compatibility_review_worksheet.json', compatibility)
    write_new(out/'ledger_binding.json', ledger_binding)
    job_summaries = [dict(id=j['id'],method=j['method'],source_path=j['source_path'],job_sha256=digest(j),arguments_sha256=digest(j['arguments']),prior_result_sha256=manifest['prior_result_sha256'][j['id']],disposition='RERUN_PRODUCER' if j['id'] in manifest['selected_jobs'] else 'REUSE_PENDING_ROOT_COMPATIBILITY') for j in compiled['jobs']]
    write_new(out/'compiled_job_bindings.json', dict(schema='trusted-unchanged-json-job-binding175-v1', status='PASS_READ_ONLY_COMPILATION', input_hashes=before, compiler_modules=compiler_modules, compiled_jobs_sha256=digest(compiled['jobs']), original_check_binding=check_binding, jobs=job_summaries, native_execution=False, designer_code_executed=False, evaluator_executed=False, api_calls=0))
    available = set(original_artifacts) | set(root_receipts_before) | set(parent_before) | set(protocol_checks['implementation_sha256']) | set(evidence) | set(compiler_modules)
    available.update(str(p) for p in [Path(__file__),RUNTIME/'checks.json',RUNTIME/'parent_manifest.json',RUNTIME/'release_manifest.json',N/'parallel_evaluation_lease.py',N/'revision_p/candidate.json',N/'revision_p/changes.patch',arithmetic_path,P/'release.lock.json',profile_path])
    available.update(str(p) for p in paths.values())
    available.update(str(out/name) for name in ['selective_plan.json','job_selection_manifest.json','compiled_job_bindings.json','compatibility_review_worksheet.json','ledger_binding.json'])
    artifact_hashes = {path:sha(path) for path in sorted(available)}
    proposed = dict(schema='selective-runtime-plan172-v3',decisions=[169,170,171,172,174,175],designer_calls=0,source_package=str(P),prior_source_package=str(OLD),original_run=str(run),submission=str(source),prior_report=str(prior_path),prior_engineering=str(engineering_path),prior_compiled=str(paths['prior_compiled']),invalidation_audit=str(audit_path),scope_receipt=str(scope_path),protocol_checks=str(RUNTIME/'checks.json'),selective_plan=selective,compatibility=None,config=str(paths['config']),original_config=stage['config'],runtime=str(paths['runtime']),ledger=str(ledger),output=str(T/f'reviews/{experiment}/D0/reevaluation_mass_p'),validation_checks=None,repair_diff=str(N/'revision_p/changes.patch'),artifact_hashes=artifact_hashes)
    prerequisites = [
        dict(id='ROOT_COMPATIBILITY',status='PENDING',requirement='Root must personally assess the bound reused jobs and retained criteria, then write a separate genuine compatibility receipt. This worksheet is intentionally rejected; do not flip its flags mechanically.'),
        dict(id='REPAIR_VALIDATION',status='PENDING',requirement='Root supplies a separate honest package-bound PASS or PASS_TARGETED_SCOPE receipt for206p. Existing arithmetic-only and runtime protocol-only checks are preserved and cannot be relabeled as native integration.'),
        dict(id='NATIVE_PREFLIGHT',status='PENDING',requirement='Root verifies all1815 original runtime pins and exact native import resolution under network-disabled8GiB shared evaluation lease. Do not launch selected evaluation until the root grants actual admission.'),
        dict(id='FINAL_OUTER_BINDING',status='PENDING',requirement='Root supplies real compatibility/validation paths, binds both files plus every compatibility evidence hash and preflight, then writes a separate outer plan. Run runner.py --check against its exact SHA before one authorized dispatch; never pass this pending document to launch.'),
        dict(id='CURRENT_PROTECTED_STATE',status='PENDING_AT_DISPATCH',requirement='Recheck task/status/source/input/artifact/native/model/accounting/cancellation holds at dispatch. This preparation makes no own-run accounting settlement judgment.'),
        dict(id='FINAL_REVIEW',status='PENDING_AFTER_EXECUTION',requirement='Any selected outcome remains provisional. Original reports and all retained rows stay unchanged. Root must resolve all175unresolved/disputed findings and conduct personal review before any score acceptance or feedback.'),
    ]
    pending = dict(schema=PENDING_SCHEMA,status='PENDING_ROOT_COMPATIBILITY_VALIDATION_AND_PREFLIGHT',created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),experiment=experiment,design='D0',launchable=False,execution_authorized=False,personal_dependency_review_complete=False,personal_inspection_complete=False,audit_complete=False,diagnosis_complete=False,final_score_approval_allowed=False,feedback_release_allowed=False,proposed_outer_plan=proposed,remaining_prerequisites=prerequisites,scope_note='Existing genuine root mass-only scope receipts are bound unchanged. This helper grants no approval and performs no evaluation.')
    write_new(out/'pending_outer_plan.json',pending)
    # Honest, expected refusals are checked without imports/native/API/keys.
    import runner
    try:
        runner.validate(out/'pending_outer_plan.json', sha(out/'pending_outer_plan.json'))
    except ProtocolError as exc:
        require(str(exc)=='Unknown execution scope','Unexpected pending-plan refusal')
        outer_refusal = str(exc)
    else:
        raise ValueError('Pending outer material unexpectedly admitted')
    require(tree(source)==before and tree(P)==source_before and tree(OLD)==old_before,'Original source/input changed during preparation')
    for path,expected in {**original_artifacts,**root_receipts_before,**parent_before}.items():verify_artifact(path,expected)
    summary = dict(schema='mass-selective-preparation-audit175-v1',status='PASS_READ_ONLY_PREPARATION_ONLY',experiment=experiment,design='D0',created_at=pending['created_at'],selected_criteria=selective['selected_criteria'],retained_criteria_count=len(selective['retained_criteria']),compiled_jobs=len(compiled['jobs']),selected_jobs=manifest['selected_jobs'],reused_jobs_count=len(manifest['reused_jobs']),compiled_jobs_sha256=manifest['compiled_sha256'],new_source_package_sha256=PINNED_PACKAGE,old_source_package_sha256=PINNED_OLD,unchanged_input_count=len(before),compiler_modules=len(compiler_modules),all_compiler_dependencies_original_byte_identical=True,original_report_unchanged=True,root_scope_receipts_unchanged=True,configuration_identity_unchanged=True,runtime_bytes_unchanged=sha(paths['runtime'])==sha(stage['runtime']),shared_ledger_path_unchanged=True,ledger_access='mode=ro; PRAGMA query_only',expected_pending_worksheet_refusal=worksheet_refusal,expected_pending_outer_plan_refusal=outer_refusal,api_calls=0,native_jobs=0,evaluations=0,score_changes=0,personal_dependency_review_complete=False,final_score_approval_allowed=False,feedback_release_allowed=False,artifact_hashes={**artifact_hashes,str(out/'pending_outer_plan.json'):sha(out/'pending_outer_plan.json')})
    write_new(out/'preparation_audit.json',summary)
    return dict(experiment=experiment,output=str(out),audit_sha256=sha(out/'preparation_audit.json'),pending_outer_plan_sha256=sha(out/'pending_outer_plan.json'),compiled_jobs=len(compiled['jobs']),selected_jobs=manifest['selected_jobs'],reused_jobs=len(manifest['reused_jobs']),status=summary['status'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--experiment',required=True,type=int,choices=[208,210])
    args=parser.parse_args()
    print(json.dumps(prepare(args.experiment),indent=2))
