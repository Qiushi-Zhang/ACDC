# ACDC — supervised mechanical-design experiments

ACDC packages the Astra-reviewed MechAscent pipeline after five design attempts (D0–D4). It combines a native CAD/engineering evaluator, model-driven design controller, a full designer packet, strict scoring, and a supervised review boundary between attempts.

**Source snapshot: `206u207-tool`.** The 903 files in `pipeline/` are preserved byte-for-byte. This is the final Astra descendant, including the published insert-tool envelope correction found during D4 review. It is not a merge of the other experiments' independent repair branches.

Start with [SETUP.md](SETUP.md). Give your supervising coding agent [MONITORED_EXPERIMENT_PROMPT.md](MONITORED_EXPERIMENT_PROMPT.md), then follow [WORKFLOW.md](WORKFLOW.md). All new runs require your own exact model choices, credentials, spending approval and native runtime preflight. Downloading this repository launches nothing.

## What is included

| Directory | Contents |
|---|---|
| `pipeline/` | Exact frozen evaluator/controller, baseline, designer packet, native interfaces, model adapters, dependency locks, tests and inherited history |
| `tools/` | Portable one-attempt launcher, strict unresolved/dispute hold, final five-receipt audit, offline source checks |
| `configs/` | Historical Astra, Fable, Sol, Sonnet, Qwen and DeepSeek examples, rebound to the exported core; no credentials |
| `supervision_reference/` | Original selective-repair, resource-admission and orchestration Python sources, with original hashes; **machine-specific reference code, not portable entry points** |
| `provenance/` | Complete package manifest, fix diffs, validation scope, and the five-attempt Astra score history |

## What the experiments established

The reviewed Astra scores were 67.730, 71.357, 76.057, 79.545 and 73.150. D4's original 78.150 decreased by five points after the fixed checker found real collisions between the published insert tool and the submitted receiver geometry. Confirmed design faults retain their rubric deductions.

The final U207 change was validated on the actual unchanged D4 AS-01 check: all 48 tool operations were checked; 25 insert-install operations had actual material-intersection witnesses. The other 16 criterion rows and 149 producer records were retained exactly. This is scoped selective integration, **not a fresh all-criteria U207 run or proof of universal checker reliability**. Previous attempts were not retroactively regraded with U207. D1's historical strength deferral remains in the record and is not an exemption for new runs. See [results](provenance/astra_results.json) and [limitations](KNOWN_LIMITATIONS.md).

## Quick offline checks

```bash
python3 -B tools/verify_snapshot.py
python3 -B -m unittest discover -s tools -p 'test_*.py'
```

These verify the source and launcher protocol without calling models or running CAD. Native runtime preflight is separate and mandatory before a paid run.

## Source identity

- Package SHA-256: `2034db2c1529d091fcf7475451e7e6b75e5ac1177125fa27378bf68fefdd1499`
- Evaluator core SHA-256: `07aa6cd612bb5d80d2681df68e036980352dadcf8eebc302ddf584aa80941166`
- Upstream lineage: `4e5d52589f622cec0a18a914a7b5ffd344ec4a16`

`provenance/package_manifest.json` is authoritative for this exported snapshot. Older readiness/manifests/README files inside `pipeline/` are historical and deliberately preserved. The top-level workflow controls new supervised runs.

Native runtime binaries, current API availability/prices, originating credentials, private session receipts, ledgers and design submissions are not bundled. This is a source distribution, not a self-contained runtime image. Public visibility does not assign a new license; the inherited [NOTICE.txt](NOTICE.txt) is retained.
