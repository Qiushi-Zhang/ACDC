# Prospective frozen-pipeline test

1. Freeze package, runtime pins, public task, budgets, model IDs and efforts before
   D0. Every submission must use the same evaluator hash and policies.
2. D0 receives only the public task, submission contract and sandbox tools.
3. D1–D3 (or the explicitly configured revision count) receive only this run's earlier immutable submissions and evaluation
   feedback. Best-so-far uses the highest complete benchmark score; equal scores
   retain the earlier design. Preserve regressions and feasibility separately.
4. Source information is retrieved independently. The configured information
   agent may choose bounded search/read actions and interpret evidence. Original
   quote, URL, exact-stock, hash and schema validators control adoption. Only
   affected catalog work is rerun.
5. No per-design changes to evaluator code, constraints, scoring or tolerances.
   No human design repairs or coaching. Format-only admission feedback remains
   available to the designer inside its original stage budget.
6. Stop and preserve a genuine evaluator error or unsupported case. Report it as
   a pipeline limitation. The specific authorized FEM-readiness/numerical policy
   zero remains distinct from a measured stress failure. Never use that policy
   to conceal a software defect or an unimplemented non-FEM capability.
7. Report attempted designs, complete evaluations, evaluator failures, design
   failures, policy zeros, information-agent calls, measured/uncertain costs and
   timing. A run stopped before the configured number of evaluations is not complete experiment acceptance.
8. Any later generic evaluator change is a new revision. Results from different
   evaluator hashes cannot be represented as a single unchanged comparison.

D6's 17 decided criteria and 428.0738-second execution are regression evidence.
They do not prove performance on unseen submissions. The prospective test is
still required; success on a few related designs would remain limited evidence,
not a universal guarantee across every model and mechanism.

Sequential comparisons freeze all model configurations before the first D0.
Each experiment starts without the other model's artifacts. Both share the same
aggregate ledger, evaluator, resource limits, iteration count, public packet and
information-agent configuration. Only designer model/provider/effort and label
may differ. Completed runs and designer time/token exhaustion advance to the next
model automatically; evaluator/transport/integrity/cancellation errors stop the
sequence. No manual repair or replay is part of the prospective protocol.
