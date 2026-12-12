# Agent-led engineering harness (048 development)

The selected evaluator model now starts the evaluation and commands native tools.
It reads the unchanged submission and rules, inspects CAD, prepares a bound model,
selects reusable engineering groups, researches decision-blocking source gaps,
records evidence-backed explanations, and publishes the report. It is not an
inspector invoked only after a monolithic evaluator has failed.

## Preserved methods

The pinned baseline is unchanged. In revision050, the versioned seat-origin
correction is the only engineering implementation change in `vendor/release044`;
that directory name is historical and its current contents are hash-pinned by
release.lock.json. See correction-050.md. Assembly lifecycle, part/tool paths,
mounting and collision checks;
manufacturing orientation/slicing/layer checks; installed-state FEM readiness,
boundary conditions, mesh, both signed loads, material allowables and numerical
validity gates all use the existing implementations. Support, kinematics,
inventory, mass and inertia remain measured/calculated. Scoring remains the
original 17-criterion/100-point arithmetic, with approved policy zeros explicit.

The agent commands tool groups, not individual arbitrary equations or replacement
loads. The harness supplies complete dependencies and caches each original job.
FEM does not silently proceed with missing boundary-condition evidence. Failed
jobs are cached too; another group request does not retry them. Only independently
validated new catalog evidence can refresh catalog jobs. Other measured results
remain unchanged.

## Tool interface

`harness_protocol.py` is the single native function-schema definition. The same
schema is sent to both supported provider adapters and validates received
arguments. Responses use the existing native function-call path, with no hidden
`tool/arguments` text envelope. Invalid arguments receive their exact schema.
Context, calls, tool actions, source research and elapsed time are bounded. Every
inference uses the existing shared durable provider ledger and selected effort.

- `read_submission`, `read_rule`: bounded text/JSON inspection.
- `inspect_body`, `inspect_pair`: original BRep measurements, even before semantic
  admission. These never certify restraints or strength by themselves.
- `prepare_checks`: complete original job compilation and explicit interpretation.
- `run_checks`: dimensions, interfaces, support, transmission, assembly,
  manufacturing, FEM, catalog, metrics, or all. Dependencies execute automatically.
- `research_catalog`: existing public research, source validators and catalog-only
  refresh. No calls for already-decided sourcing; no fabricated missing facts.
- `read_result`: complete hash-bound evidence, paged by JSON pointer.
- `explain_criterion`: the agent's interpretation with evidence IDs from this run.
- `finish`: a complete reporting structure, including explicit unevaluated rows.

The current lightweight report layer accepts agent explanations and source
interpretation; it does not replace measured criterion outcomes with unconstrained
LLM grades. Moving additional rubric judgments to an agent requires explicit
evidence and scoring contracts, not an undocumented override.

## Interpreted metadata

`published-vocabulary-interpretation-v1` allows the agent to request the logical
generic MOTOR role for an originally declared SUPPLIED MOTOR_ROTOR/MOTOR_STATOR,
and the published supplied-motor connection alias for its exact declared unit and
motion query. This policy is explicit for this new version. Original schema/rule
violations and outcomes in older experiments are never rewritten.

A separate view records original and interpreted hashes and every old/new value.
No CAD, mesh, quantities, procurement selection, geometry, support freedom, axis,
material, load or allowable changes. All original engineering guards still run.
The view freezes before any engineering group executes. These are the two
currently supported vocabulary rules, not a universal semantic-repair claim.

## Outcomes and experiment use

Deterministic final submission rejection keeps its explained zero-and-continue
policy. Early CAPABILITY_ERROR produces explicit unresolved rows, not a crash
from demanding nonexistent criterion results. Engine/transport/integrity failures
are reported with null score and original evidence. An agent explanation never
turns these into a physical failure. A completed benchmark requires all original
engineering obligations and complete criterion results.

Use `config/agent-led-048.json`, or configure `--evaluation-mode agent_led` with
independently selected designer/evaluator models and reasoning. Existing configs
retain their old programmatic mode; no previous frozen run changes. All code is
packaged by the existing GitHub-ready Python packaging workflow.

This is a development coordinator. Unit tests and scripted CAD-tool replays are
not live-model acceptance. No new hillclimbing experiment is launched by this
change. The known original FEM normal-selection limitation remains an explicit
engine limitation; this harness cannot self-patch it during a frozen run.
