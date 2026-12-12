"""PROPOSAL ONLY: explicit invalidation of a falsely reported resolution.

No filesystem, CAD, provider, execution, score publication, or approval actions.
The current runner/worker do not accept this schema. Original reports are never
rewritten or passed through a fabricated 'unresolved' projection. A separate
review overlay admits only a bound, independently invalidated claim for repair.
"""
import copy
import protocol_v2 as v2

SCHEMA = 'selective-reviewed-dispute172-v3-PROPOSAL'
AUDIT_SCHEMA = 'criterion-resolution-invalidation-v1'
SCOPE_SCHEMA = 'explicit-disputed-criterion-scope-v1'
DECISIONS = {171, 172, 174, 175}
ProtocolError = v2.ProtocolError
digest = v2.digest


def require(ok, reason):
    if not ok:
        raise ProtocolError(reason)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _scope(scope):
    v2._clean(scope)
    require(isinstance(scope, dict) and scope.get('experiment') in (207, 208, 209, 210)
            and scope.get('design') in ('D0', 'D1', 'D2', 'D3', 'D4')
            and scope.get('total_attempts') == 5
            and scope.get('feedback_released') is False
            and v2._sha(scope.get('review_request_sha256'))
            and v2._sha(scope.get('configuration_identity')),
            'Missing unreleased own-run review boundary')


def _evidence(entries, verify_artifact):
    require(callable(verify_artifact), 'Independent artifact verification callback required')
    require(isinstance(entries, dict) and set(entries) == {'independent_audit', 'source', 'submission'},
            'Need independent audit, source, and actual submission evidence')
    for role, item in entries.items():
        require(isinstance(item, dict) and set(item) == {'path', 'sha256'}
                and _text(item['path']) and v2._sha(item['sha256']), 'Unbound '+role+' evidence')
        # Exact True prevents an accidentally omitted verifier return from passing.
        require(verify_artifact(item['path'], item['sha256']) is True, 'Evidence verification failed: '+role)


def _invalidation(prior, profile, old_binding, audit, scope_receipt, verify_artifact):
    rows, projected = v2._projected(prior, profile)
    v2._clean(audit); v2._clean(scope_receipt)
    require(isinstance(audit, dict) and audit.get('schema') == AUDIT_SCHEMA,
            'Explicit invalidation audit required')
    _scope(audit.get('scope'))
    require(audit.get('decision') == 'INVALIDATE_REPORTED_RESOLUTION'
            and audit.get('personal_audit_complete') is True
            and audit.get('prior_report_sha256') == digest(prior)
            and audit.get('profile_sha256') == digest(profile)
            and audit.get('old_binding') == old_binding
            and audit.get('input_hashes') == old_binding['input_hashes'],
            'Invalidation is not bound to this original report/source/input')
    invalid = v2._rows(audit.get('criteria'), rows, exact=False)
    require(bool(invalid), 'Empty invalidation is not a scope extension')
    for key, finding in invalid.items():
        require(projected[key]['fully_resolved'] is True, 'Invalidation is only for reported-resolved claims')
        require(not (audit['scope']['experiment'] == 207 and audit['scope']['design'] == 'D1' and key == 'HC-05'),
                'Historical 207D1 HC-05 is explicitly deferred')
        # Unit-level disputed credit needs a further dedicated contract. Never
        # discard a whole population certificate merely to reopen one unit.
        require(rows[key].get('partial_credit') is None and rows[key].get('sourcing_credit') is None,
                'Occurrence/sourcing invalidation needs a separate unit-level contract')
        require(finding.get('classification') == 'CONFIRMED_EVALUATOR_BUG'
                and finding.get('old_criterion_sha256') == digest(rows[key])
                and finding.get('old_projection_sha256') == digest(projected[key])
                and _text(finding.get('reason')) and _text(finding.get('false_resolution_finding')),
                'No bound finding invalidating this resolution')
        methods = finding.get('producer_methods')
        require(isinstance(methods, list) and methods and all(isinstance(m, str) for m in methods)
                and len(set(methods)) == len(methods)
                and set(methods) <= set(v2.PRODUCERS[key]), 'Unmapped invalidated producer')
        _evidence(finding.get('evidence'), verify_artifact)
    require(audit.get('unaffected_criterion_sha256') == {k:digest(r) for k,r in rows.items() if k not in invalid}
            and audit.get('dependency_conflicts') == [] and _text(audit.get('retention_reason')),
            'Remaining criterion validity/dependency impact was not explicitly reviewed')
    wanted = [key for key in profile['criteria'] if key in invalid]
    require(isinstance(scope_receipt, dict) and scope_receipt.get('schema') == SCOPE_SCHEMA
            and scope_receipt.get('decision') == 'ADMIT_INVALIDATED_CLAIMS_AS_REVIEW_UNRESOLVED'
            and set(scope_receipt.get('decisions', [])) == DECISIONS
            and scope_receipt.get('scope') == audit['scope']
            and scope_receipt.get('prior_report_sha256') == digest(prior)
            and scope_receipt.get('invalidation_audit_sha256') == digest(audit)
            and scope_receipt.get('invalidated_criteria') == wanted
            and scope_receipt.get('valid_resolved_rows_retain_exact') is True
            and scope_receipt.get('published_prior_unchanged') is True
            and scope_receipt.get('feedback_release_allowed') is False
            and _text(scope_receipt.get('reason')),
            'Explicit supervisor scope receipt required; no silent resolved-row override')
    return rows, projected, invalid


def propose_plan(prior, profile, attribution, old_binding, new_binding, audit,
                 scope_receipt, verify_artifact, selected=None):
    """Return a non-launchable, exactly bound proposed selective plan.

    Original unresolved targets still need v2 attribution. Newly disputed
    targets additionally need a separate audit and explicit scope receipt.
    Every invalidated target must be selected; no invalidated result may hide
    among retained rows. Additional invalidated prerequisites fail at reuse.
    """
    v2._binding(old_binding); v2._binding(new_binding); v2._clean(attribution)
    require(old_binding['input_hashes'] == new_binding['input_hashes'] == prior.get('input_hashes')
            and prior.get('release') == old_binding['release']
            and old_binding['package_sha256'] != new_binding['package_sha256'],
            'Inputs changed or repair package is not separate')
    rows, projected, invalid = _invalidation(prior, profile, old_binding, audit, scope_receipt, verify_artifact)
    require(isinstance(attribution, dict) and set(attribution.get('decisions', [])) == {171, 172},
            'Original fault-attribution decisions required')
    diagnoses = v2._rows(attribution.get('criteria'), rows, exact=False)
    wanted = list(diagnoses) if selected is None else selected
    require(isinstance(wanted, list) and wanted and all(isinstance(k, str) for k in wanted)
            and len(set(wanted)) == len(wanted) and set(wanted) <= set(diagnoses)
            and set(invalid) <= set(wanted), 'Invalid selected/disputed population')
    wanted = [key for key in profile['criteria'] if key in wanted]
    methods = set()
    for key in wanted:
        diagnosis = diagnoses[key]
        require(not projected[key]['fully_resolved'] or key in invalid, 'Valid resolved criterion cannot be selected')
        require(diagnosis.get('classification') == 'CONFIRMED_EVALUATOR_BUG' and _text(diagnosis.get('reason')),
                'Selection requires established evaluator cause')
        evidence = diagnosis.get('evidence_hashes')
        require(isinstance(evidence, dict) and evidence and all(_text(k) and v2._sha(v) for k, v in evidence.items()),
                'Unbound diagnosis evidence')
        for path, expected in evidence.items():
            require(verify_artifact(path, expected) is True, 'Diagnosis evidence verification failed')
        producers = diagnosis.get('producer_methods')
        require(isinstance(producers, list) and producers and all(isinstance(m, str) for m in producers)
                and len(set(producers)) == len(producers) and set(producers) <= set(v2.PRODUCERS[key]),
                'Unmapped producer')
        if key in invalid:
            require(producers == invalid[key]['producer_methods'], 'Audit and selection producer scope differ')
        methods.update(producers)
    core = dict(schema=SCHEMA, proposal_only=True, execution_authorized=False, feedback_release_allowed=False,
                selected_criteria=wanted, producer_methods=sorted(methods),
                originally_unresolved_criteria=[k for k in wanted if not projected[k]['fully_resolved']],
                disputed_resolved_criteria=[k for k in wanted if k in invalid],
                retained_criteria=[k for k in profile['criteria'] if k not in wanted],
                prior_report_sha256=digest(prior), profile_sha256=digest(profile),
                old_binding=copy.deepcopy(old_binding), new_binding=copy.deepcopy(new_binding),
                prior_criterion_sha256={k:digest(r) for k,r in rows.items()},
                prior_projection_sha256={k:digest(r) for k,r in projected.items()},
                attribution=copy.deepcopy(attribution), invalidation_audit=copy.deepcopy(audit),
                invalidation_audit_sha256=digest(audit), scope_receipt=copy.deepcopy(scope_receipt),
                scope_receipt_sha256=digest(scope_receipt),
                review_overlay={k:dict(status='DISPUTED_RESOLUTION', original_reported_resolved=True,
                    original_criterion_sha256=digest(rows[k]), original_projection_sha256=digest(projected[k])) for k in invalid},
                policy='Recompute only original unresolved or explicitly invalidated claims; retain every valid sibling exactly')
    return dict(core, plan_sha256=digest(core))


def _plan(plan):
    v2._clean(plan)
    require(isinstance(plan, dict) and plan.get('schema') == SCHEMA
            and plan.get('proposal_only') is True and plan.get('execution_authorized') is False
            and plan.get('feedback_release_allowed') is False, 'Not a non-launchable proposal')
    require(plan.get('plan_sha256') == digest({k:v for k,v in plan.items() if k != 'plan_sha256'}), 'Proposal changed')


def stage_candidate_rows(plan, prior, candidate, profile, verify_artifact):
    """Pure merge INTENT, with no score calculation/publication or release.

    Preserves rows and full-population decided units using existing v2 rules.
    A future reviewed runner must run unchanged project(), prove exact retained
    projection rows, bind job/evidence versions, then require final review.
    """
    _plan(plan)
    expected = propose_plan(prior, profile, plan['attribution'], plan['old_binding'], plan['new_binding'],
                            plan['invalidation_audit'], plan['scope_receipt'], verify_artifact,
                            plan['selected_criteria'])
    require(expected == plan, 'Proposal semantics changed')
    v2._clean(candidate)
    require(isinstance(candidate, dict) and 'score_projection' not in candidate
            and candidate.get('release') == plan['new_binding']['release']
            and candidate.get('input_hashes') == plan['new_binding']['input_hashes'], 'Candidate binding differs')
    old, projection = v2._projected(prior, profile)
    new = v2._rows(candidate.get('criteria'), profile['criteria'], exact=False)
    require(set(new) == set(plan['selected_criteria']), 'Candidate must contain exactly selected criteria')
    merged = []; origins = {}; retained_units = {}
    for key, rule in profile['criteria'].items():
        if key in new:
            row, retained = v2._merge_units(old[key], new[key], rule['weight'])
            if key == 'SRC-01':
                retained = v2._sourcing_units(old[key], row, rule['weight'], plan['new_binding']['input_hashes'])
            retained_units[key] = retained
            origin = 'SELECTIVE_INVALIDATED_CLAIM' if key in plan['disputed_resolved_criteria'] else 'SELECTIVE_UNRESOLVED_CLAIM'
        else:
            row = copy.deepcopy(old[key]); origin = 'RETAINED_EXACT'
        merged.append(row)
        origins[key] = dict(origin=origin, old_criterion_sha256=digest(old[key]),
                            proposed_criterion_sha256=digest(row),
                            package_sha256=plan['old_binding' if key not in new else 'new_binding']['package_sha256'])
    return dict(schema=SCHEMA+'-merge-intent', status='PROPOSED_UNPROJECTED_UNREVIEWED',
                plan_sha256=plan['plan_sha256'], original_report_sha256=digest(prior),
                candidate_report_sha256=digest(candidate), criteria=merged, criterion_origins=origins,
                retained_projection_rows=[copy.deepcopy(projection[k]) for k in plan['retained_criteria']],
                retained_decided_units=retained_units, proposed_score=None,
                final_score_approval_allowed=False, feedback_release_allowed=False,
                unresolved_blockers='Caller must validate native execution, unchanged projection, dependencies and final personal review')
