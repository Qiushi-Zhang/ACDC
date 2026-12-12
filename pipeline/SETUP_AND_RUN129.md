PIPELINE158 STATUS: implemented, fresh integration validation pending; no new run authorized. Follow ASSEMBLY_BEARING158.txt and exact typed158 schema. Older acceptance claims below refer to their named historical versions only. Future testing requires fresh Claude generation under158 and preserved receipts; do not run old fixtures as158 acceptance.

# Setup and run the typed pipeline

1. Read README_TYPED129.md and RELEASE_READINESS.json. Use a fresh output
   directory and an isolated checkout; never resume an old experiment with new
   rules. Retain historical submissions/results.
2. Use Python3.12+, the dependencies in pyproject.toml, Linux bubblewrap and the
   exact FreeCAD, CAD-library, Bambu and solver runtime hashes in runtime.lock.json.
   Supply a runtime JSON with only freecad, cadlibs and bambu directory paths.
   The original exported Bambu profiles remain required; similarly named bundled
   defaults are not interchangeable. The included runtime_support_126
   supplement supplies the four pinned metadata/profile JSON files.
3. From this package run `python3 -m mechascent verify`, then
   `python3 -m mechascent doctor --runtime /absolute/runtime.json`.
   Do not bypass hash, dependency, namespace or memory checks.
4. Give the designer the complete designer_packet. It must explicitly
   acknowledge the complete packet. Run
   `python3 -m mechascent.typed_cli /absolute/submission` for strict preflight.
   Final accepted geometry must match all STEP hashes and feature references.
5. Inspect config/typed-astra-low-129.json. It defines D0 plus FOUR revisions,
   LOW Astra design, HIGH Astra sourcing, unchanged stage limits and explicit
   provider caps. Set your own spending controls before authorizing a run.
   evaluation_mode must be typed_programmatic. Do not use legacy agent_led or
   programmatic configurations: production rejects those in this version.
6. Prepare a reviewable plan (no paid calls):

       python3 -m mechascent plan --config config/typed-astra-low-129.json \
         --runtime /absolute/runtime.json --output /absolute/new-run \
         --ledger /absolute/api_spend.sqlite

7. Review the plan and frozen inputs before an explicitly authorized launch.
   Use the matching CLI run command shown by `python3 -m mechascent run --help`.
   Interactive credentials are kept in memory. This workspace's saved dedicated
   keyring bridge may be used by an authorized local launcher; never ship keys,
   inspect unrelated records or put credentials into command lines or GitHub.
8. For a saved design, `mechascent evaluate` with the same config/runtime and
   `--local-only` performs mechanical work without paid sourcing. Its result
   honestly leaves SRC-01 pending. Omitting local-only requires explicit paid
   sourcing authorization and credentials. The sourcing result cannot alter the
   other16criteria.
9. Preserve result.json, engineering_report.json, individual obligations,
   CAD/FEM fields, source/input/runtime bindings, sourcing evidence and usage.
   Check benchmark decisions separately from physical measurement coverage:
   explained policy zero is resolved but has no invented stress/inertia.

No run is launched by installing, inspecting, validating or planning the package.
The old autonomous campaign remains stopped unless separately resumed.
