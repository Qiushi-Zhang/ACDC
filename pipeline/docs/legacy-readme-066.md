Revision050: explicitly referenced, verified interference-fit CAD faces supply the nominal seat origin. Redundant declared origin discrepancies are audited under `measured-seat-origin-v1`; CAD, physical fit checks and seat freedoms are unchanged. See [the correction and continuation](docs/correction-050.md). The agent-led harness and its current stop rules remain; no experiment starts automatically.

Revision048 introduced the evaluator agent commanding reusable engineering tools through native function calls. Use `config/agent-led-048.json` (bound to this package's release). See [agent-led harness](docs/agent-harness.md) for its implemented scope and limitations.

The following documents the retained legacy programmatic mode.

Submission rejection policy (047): final submitted designs rejected by deterministic admission checks receive 0 experiment points, retain exact rejection reasons and REJECTED_INPUT status, and advance to the next configured revision. Engineering criteria not evaluated remain unmeasured. Evaluator/runtime/integrity errors still halt. See packet/SUBMISSION_REJECTION_POLICY_V1.txt.

# MechAscent experiments

Revision045 adds shared evaluation inspection around the unchanged revision044
mechanical evaluator. All unresolved criterion families and evaluator errors,
including unknown future categories, enter a bounded inspection queue. The
selected information model and reasoning effort remain configurable; the current
experiment configuration selects GPT-6 Astra high.

The agent can inspect original submitted JSON, measured CAD, and hash-bound
credential-free worker logs. Structured diagnoses are hypotheses. Only registered
deterministic validators can adopt evidence and rerun affected jobs. This version
neither edits designs nor allows a model to change code, physics, thresholds,
loads, supports, allowables, or scores during a run.

**Inspection coverage is not universal automatic repair.** The current scoring
consumer still covers validated finite axial escape; source research retains its
existing independent validators. A geometry interpretation needing a new
validator or an evaluator coding defect remains a reported stop. The stopped
Fable044 run is preserved; this package has not restarted it. See
[information tools and limits](docs/information.md).

## Status and scope

Release040 has audited regression results, including D6, and a prior new Sol
design. **This is not evidence of universal or prospective zero-shot readiness.**
D6 was a known case. The requested new experiment is a prospective test of the
frozen pipeline: a fresh **D0 plus three revisions (D1–D3)** per model. No historical D0–D10 design is supplied to a fresh designer. The explicitly
authorized continuation alone reuses the exact submitted Fable D0 and its own
corrected evaluation; Haiku receives no Fable design or feedback.

No paid experiment starts when installing, configuring, verifying or testing.
Results from unit tests and simulated provider responses are not live-model
acceptance. See [validation](docs/validation.md) and the
[prospective evaluation protocol](docs/protocol.md).

## Install

Linux x86-64, Python 3.12, bubblewrap, and a working systemd user session are
required. The designer runs in a separate filesystem/network namespace and
memory-limited scope. CAD/slicer/numerical runtime bundles are external artifacts;
they are intentionally not committed to Git. The exact baseline Python source is
included. See [runtime setup](docs/runtime.md).

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
cp config/runtime.example.json config/runtime.local.json
# Set local paths to the pinned runtime bundles in runtime.local.json.
python -m mechascent verify
python -m mechascent doctor --runtime config/runtime.local.json
python -m unittest discover -s tests -v
```

## Select agents and reasoning effort

```bash
python -m mechascent models
python -m mechascent configure \
  --designer-model claude-fable-5-2 --designer-effort medium \
  --evaluator-model gpt-6-astra --evaluator-effort high \
  --revisions 3 --output config/run.local.json
```

The `evaluator` configuration is the **on-demand information agent**, not an LLM
judge. Mechanical checks may finish with zero calls, as D6 did. Actual native
request payloads record the configured effort. Unsupported model/effort
combinations fail before inference. The registry supports Fable 5.2, Haiku 5.5 and Astra
in either role; extending it requires explicit capability/pricing data
and validation, not a silent model substitution.

## Plan and run

```bash
python -m mechascent plan --config config/run.local.json \
  --runtime config/runtime.local.json --output runs/fable-001 \
  --ledger /absolute/path/to/existing/shared-api-spend.sqlite

python -m mechascent run --config config/run.local.json \
  --runtime config/runtime.local.json --output runs/fable-001 \
  --ledger /absolute/path/to/existing/shared-api-spend.sqlite
```

Use the **same existing aggregate ledger** for work under the same authorization;
do not reset it for a retry or new run. The example caps are $50 per provider,
including retained uncertain usage. A budget stop is reported honestly; these
caps do not guarantee completion of the configured designs. The OpenAI route is the US API
with 10% regional pricing uplift. Costs are token-based estimates, not invoices.

`run` asks for credentials on the local terminal with echo disabled. Keys remain
in memory, are absent from configuration and transcripts, and are never exposed
to the designer sandbox or CAD worker. Existing services are not inspected,
restarted or modified. This standalone runner cannot inherit keys held by another
service. The current development gateways support only smaller evidence models;
they cannot run this Fable/Astra experiment unchanged.

Every run saves its resolved configuration, evaluator hash, controller hashes,
public input hashes, native call receipts, budgets, immutable submissions,
evaluations, scores, best-so-far design and reasons for stopping. Duplicate output
directories are refused. Interrupted or uncertain calls are not automatically
repeated. There is currently **no automatic resume**; preserve partial runs.

For one submission, use `evaluate` with the same config/runtime/output/ledger
arguments. `--local-only` deliberately disables paid evidence assistance; it does
not turn unresolved facts into passes or alter scoring.

## Sequential comparison without intervention

`config/sequence.fable-haiku.json` prepares Fable 5.2 medium first, then Haiku 5.5
medium. Each gets a fresh D0 and three revisions (four designs); both use Astra
high only for registered information gaps. No previous model's designs or feedback
cross into the next experiment. Model pricing is pinned from the official
[Haiku 5.5 specification](https://platform.claude.com/docs/en/models/haiku-5-5/overview),
including its higher rates above 100,000 input tokens.

```bash
python -m mechascent sequence-plan --manifest config/sequence.fable-haiku.json \
  --runtime config/runtime.local.json --output runs/fable-haiku-001 \
  --ledger /absolute/path/to/existing/shared-api-spend.sqlite
# Use the exact plan_sha256 printed by preparation:
python -m mechascent sequence-run --output runs/fable-haiku-001 \
  --plan-sha256 EXACT_PREPARED_PLAN_SHA256
```

Preparation is unpaid. Both complete configurations, runtime pins, core and runner
hashes are fixed before any design. `sequence-run` uses the existing memory-only
terminal startup once and advances automatically. No human edits, extra coaching,
model substitution, per-design repair, retries or resume occur. The ledger and its
existing reservations are shared; a new model does not reset the caps. A designer
stage that exhausts its time/token allowance is preserved and ends that model's
run, then the next model starts fresh. An evaluator, transport, cancellation or
integrity error stops the entire sequence for reporting. An early stop is not a
completed four-design experiment.

## Benchmark rules

17 criteria, 100 points, uniform nominal 0.6 mm FEM at both required signed loads.
Computed complete stress is compared with the original material allowables;
rotation/displacement thresholds are diagnostics only. FEM readiness is checked
from the submitted installed-state model independently of assembly-path/tool
failures. Valid stress gets the normal strength score. An unevaluable FEM gets
the specifically authorized explained policy zero and null stress. Coding,
integrity and unsupported-capability errors are not silently converted to zero.
Proven unrestrained operating motion gets zero inertia points with null physical
inertia. Assembly failures remain separate.

Current contract notes in `packet/` take precedence over contradictory historical
numbered notes; `packet/task.txt` names the current precedence explicitly. The
evaluator's historical source files are retained unchanged for reproducibility.

## GitHub

This repository excludes runtime binaries, machine-specific configuration, API ledgers,
credentials and run artifacts. CI performs offline package/configuration/native
payload/ledger/protocol tests and verifies the frozen evaluator hash. CI does not
pretend to execute full CAD/FEM without the external pinned runtime.

No GitHub remote or push is performed automatically. Repository ownership and
licensing remain with the source owner; no new redistribution license is assumed.


## Feedback revision056

`mechascent/feedback.py` creates deterministic criterion explanations, affected occurrence lists, support directions, exact source failures and separate FEM/inertia policy-zero descriptions. `feedback.txt` is the compact entry point; `feedback.json` contains structured facts. Later designers can follow verified pointers into `evaluation.json` and `engineering_evidence.json`. These additions preserve all original criterion fields and scores. Preview truncation is explicit. Full primitive evidence is bound by canonical JSON SHA256 and delivery refuses a mismatch. No model call is needed for feedback.

Example config: `config/fable-medium-056.json` selects Claude Fable5.2 medium, GPT-6 Astra high, freshD0 plus five revisions. Shared provider budgets must not be reset. Frozen055 and earlier results remain separate.

### Development060 sourcing authority

In the agent-led harness, Astra now completes SRC-01 directly using
`research_catalog`, `read_source` and `submit_sourcing_result`. No legacy
supplier parser or CAD/catalog comparison issues the sourcing verdict. The
controller checks record integrity and calculates the 5-point purchased-unit
fraction. See `packet/AGENT_SOURCING_060.txt` and
`mechascent/agent_sourcing.py`. All vendored mechanical algorithms and the other
sixteen criteria are unchanged. Historical standalone vendor entry points retain
their historical behavior; use the agent-led harness for this version.
