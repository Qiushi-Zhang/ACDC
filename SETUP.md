# Local setup and commands

Use a Linux x86_64 computer with Python3.12, bubblewrap/user namespaces, a working systemd user bus and cgroup memory enforcement. Provide enough RAM for actual concurrent workloads; 10GiB/8GiB are ceilings, not reservations. Start sequentially if resources are tight. macOS/Windows require a compatible Linux environment and the same actual runtime checks; this package has not been validated there.

Clone `https://github.com/Qiushi-Zhang/ACDC.git` with `git clone --branch ACDC https://github.com/Qiushi-Zhang/ACDC.git`, then enter `ACDC`. Create a virtual environment outside the frozen pipeline and install its declared Python dependencies (requests>=2.31,<3; jsonschema>=4.10,<5; Pillow>=10,<12). Run all Python commands with `-B` to avoid adding cache files to pinned sources. Do not pip-install into or rewrite `pipeline/`.

Provision the exact three native bundles described by `pipeline/runtime.lock.json` and `pipeline/vendor/release044/evaluator/fem/runtime_binding.json`:

* FreeCAD AppRun bundle with its packages.txt, FreeCAD/Part modules, gmsh and ccx.
* Python3.12 cadlibs containing the pinned CAD/numerical dependencies and their transitive libraries.
* Bambu runtime, slicer/profiles and Xvfb. `pipeline/runtime_support_126/` contains support metadata, not the full native binaries.

Set local absolute locations in a private copy of configs/runtime.example.json. Obtain the recorded bundles from their distributor/originating operator; this repository does not host them or provide an independently verified automatic download/rebuild recipe. A generic latest FreeCAD/pip installation is not proven equivalent. Missing artifacts are a real setup blocker. Never relax or automatically regenerate the pins. `runtime.py` maps the old absolute ABI paths inside a mount namespace; you do not need to create those paths on your host or edit frozen source to relocate the bundles.

Examples are also provided for Astra, Fable, Sol and Sonnet, preserving their historical model/effort pairs. For OpenAI use `--designer-base https://api.openai.com/v1`; for Claude use `--designer-base https://api.anthropic.com/v1`. Each separate experiment must have a unique ID.

Choose exact supported models/efforts and verify availability/pricing in your own provider accounts. Examples use Qwen3.8-max LOW and DeepSeek-flash HIGH because those pairs exist in this snapshot's catalog; they are editable proposals before freezing, not a recommendation or availability guarantee. Existing Qwen4-max is also cataloged. A new model or changed rate catalog needs a separately versioned, validated package and source acceptance. Sourcing remains gpt-6-astra HIGH. Both runs need your own OpenAI key plus their respective designer key. Qwen requires your account's official HTTPS `/compatible-mode/v1` endpoint; DeepSeek uses `https://api.deepseek.com/v1`.

Copy the chosen example config outside the source directory, set your spending caps (examples use explicit null = uncapped), and use distinct integer experiment IDs, e.g.301 and302. All slots use the SAME private campaign root for locking. The launcher uses one persistent ledger per designer provider inside that root (for example ledger-qwen.sqlite3 and ledger-deepseek.sqlite3). Experiments sharing a provider also share that provider ledger and must use the identical cap policy. OpenAI-only experiments have one OpenAI cap. These are not separate caps per iteration. Each ledger persists through that provider's five attempts and repairs. Allocate the desired total OpenAI sourcing cap between the selected provider ledgers BEFORE launch (the allocations must sum to no more than the owner-approved total); aggregate reporting sums those ledgers. There is no single cross-provider global cap in this unmodified snapshot. Never reset any ledger to evade limits. No originating authorization transfers to your machine.

Example non-paid source/config check, from this directory (replace absolute paths):

```bash
python3 -B tools/verify_snapshot.py
python3 -B tools/supervise.py check --config /ABS/private/qwen.json --runtime /ABS/private/runtime.json --campaign /ABS/private/campaign --experiment 301 --designer-base https://dashscope-intl.aliyuncs.com/compatible-mode/v1
python3 -B tools/supervise.py preflight --config /ABS/private/qwen.json --runtime /ABS/private/runtime.json --campaign /ABS/private/campaign --experiment 301 --designer-base https://dashscope-intl.aliyuncs.com/compatible-mode/v1
```

`check` validates source/config/history and local runtime paths, with no API or native job. `preflight` additionally runs actual doctor/numerical pins and the network-disabled10GiB sandbox. `run` repeats real preflight before paid work. The Qwen URL above is an example official region, not a substitute for your account's region.

After local owner approval, write a private authorization JSON from configs/authorization.example.json with the exact configuration_identity printed by check, package hash, experiment ID and exact designer_base. Approved=true must reflect actual owner authorization. Launch from an interactive terminal:

```bash
python3 -B tools/supervise.py run --config /ABS/private/qwen.json --runtime /ABS/private/runtime.json --campaign /ABS/private/campaign --experiment 301 --designer-base https://dashscope-intl.aliyuncs.com/compatible-mode/v1 --authorization /ABS/private/authorization-qwen.json
```

The terminal prompts for hidden keys and keeps them in memory. Do not redirect keys into logs or shell commands. This baseline portable launcher prompts per invocation; a supervisor may create a separately reviewed local keyring adapter, enrolling only the new owner's credentials, for unattended work. The repository contains no secret values or portable secret store.

Each command claims exactly one stage and stops after its evaluation for review. For D1 add `--history /ABS/private/reviews/D0/review_receipt.json`; D2 requires D0,D1 in order, and so on. The next invocation must use the same experiment, stable configuration and exact own prior receipts. A claimed stage cannot be rerun by this launcher. If it fails, preserve the claim and diagnose; do not delete evidence to obtain a fresh attempt.

For DeepSeek use the DeepSeek config, experiment302 and official DeepSeek endpoint, with the SAME campaign root. Designers can run concurrently in separate terminals; numerical evaluations share an advisory lock before their deadline. Other repair tools must honor that same lock too. Use a durable terminal/session manager on the local computer; do not close a terminal that owns a live job.

After reviewing D4, call `final-audit` with all five own receipts. It dispatches no designer. It validates the chain and strict all-resolved gate and writes final_audit.json; the supervising agent still produces plots/report and verifies accounting. There is no blanket approve or fabricated-receipt command.

For a justified evaluator descendant use `--source`, `--manifest` and `--source-acceptance` pointing to its new directory, full file manifest and PASS receipt with package_sha256, personal_inspection_complete=true and bound evidence_hashes. Change only release_sha256 in the stable config when accepting a new evaluator. Keep each earlier source/config/report and actual review immutable. Read WORKFLOW.md before repair work.

The `supervision_reference/` sources are preserved for implementation lineage and porting, not executable setup commands. They still refer to the original work/output layouts, task admission and keyring adapter. Do not run their launchers directly on a new computer. Keep repair code in a separately frozen local descendant and validate its plan/import paths, selected scope, native integration and resource lock before use. The portable `tools/supervise.py` does not automatically repair or approve a result.
