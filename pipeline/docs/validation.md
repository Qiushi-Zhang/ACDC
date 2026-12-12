# Revision044 validation

The nominal-insert correction passes 587 unique isolated CAD tests (23 historical
fixture exclusions and 20 duplicate imports suppressed), including eight new
plain-cylinder regression cases. All 18 receiver records in the unchanged Fable
D0 pass; its four output insert sites pass. A prior reporting-assertion failure
and two test-launch setup failures remain in the external audit evidence.
53 package/controller tests cover exact D0 copying, stale evidence rejection,
configuration/model consistency and the Fable/Haiku sequence. Full D0 evaluation
and later live designs are separate acceptance evidence, not inferred from tests.

The historical validation below describes the preserved earlier versions.

# Package validation

The exact release040 core contains 297 files and the pinned baseline contains
152 files. `mechascent verify` rechecks their original manifests. The package
does not include historical designs or imply that known regression cases are
prospective tests.

Current package checks:

- Offline configuration, native model/effort payload, strict response receipt,
  shared-budget, six-stage hillclimb and information-loop tests.
- Actual systemd/bubblewrap designer sandbox: successful terminal CAD import,
  original public input readable, host home absent, zero inference calls.
- Original D6 submission preflight: READY. No CAD edits or full FEM rerun.
- Empty submission through the packaged frozen worker: REJECTED_INPUT with null
  score; zero inference calls.
- Actual CAD inspection actions against immutable D6: body/face and pair
  measurements, original report/input/runtime binding, source unchanged.
- Real CAD axial-escape fixtures: clear continuous escape accepted; blocked
  volume and original restrained motion rejected; stale network rejected. The
  fixture producer replay is mocked explicitly, so this is consumer validation,
  not a fresh whole-design support analysis.

Initial integration failures are retained outside the distributable repository:
systemd access under the execution sandbox, missing CAD runtime library/cache
setup, an incompatible Python3.12 numerical-library path in the Python3.11 CAD
child, a fixture compound/solid setup error, and integer-axis normalization.
The runtime separation and normalization defects were fixed; final successful
checks use the corrected code. No provider calls or evaluator-physics changes
were needed.

CI runs offline tests. Real CAD checks require the pinned external runtime.
There is no claim of live target-model acceptance or universal evaluator
coverage. No paid six-design experiment has started.

## Sequential comparison preparation 042

48 offline tests pass, including two four-design simulated chains, fresh-D0 input
isolation, preservation of the existing shared ledger, pricing at Haiku's 100,000
input-token boundary, native adaptive-effort payloads, prospective code/config
bindings, and stop behavior for evaluator and transport errors. The real pinned
runtime doctor passes; all 297 release040 files remain unchanged. These are runner
validation results, not eight actual designs or live provider acceptance.

The new source package and prepared sequence are ready. No new wheel was built:
the attempted build environment lacked pip. The prior 041 wheel remains unchanged
and does not include the sequence additions. The source checkout can run directly
with the already checked runtime/dependencies. Native execution still requires a
permitted transport carrying the configured models; the protected legacy evidence
gateways do not implement the native designer/information protocol.
