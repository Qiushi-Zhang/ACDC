FULL-FEM.11 UPDATE: see contract/GENERAL_SEATED_FEM_11.txt (or GENERAL_SEATED_FEM_11.txt in this directory). Unloaded rigid modes are now handled by a validated quotient solve; all fixed physical constants, partial-credit and assembly-failure score policy remain. Conditional diagnostics do not rewrite frozen results.

MECHASCENT V2 — full-fem.10 / EXPERIMENTAL

Complete benchmark profile: 17 criteria, 100 points, including HC-05 nominal
multi-part FEM with uniform nominal 0.6 mm deformable mesh. The preserved
benchmark_no_torque profile excludes HC-05 and has 16 criteria / 93.8 points.

Read contract/DESIGNER_CONTRACT.txt, PARTIAL_CREDIT_10.txt, FEM_NOMINAL_0P6.txt,
FEM_READINESS_5.txt, ASSEMBLY_FAILURE_SCORING_9.txt and BEARING_SUPPORT_MODEL.txt.
MF-01 (10 points) and FR-02 (9 points) now give occurrence-based functional
credit. Full binary feasibility remains separate. Unresolved findings retain
null totals and bounded partial contributions; they are not physical failures.

python3 cli.py preflight /absolute/submission --scope benchmark
python3 cli.py evaluate /absolute/submission --scope benchmark --output /absolute/new_attempt --catalog /absolute/evaluator_catalog

Catalog evidence belongs to independent evaluator retrieval, not the designer.
The CAD worker never executes build.py or calls a model. Standalone execution
without required evidence retains the gap. Pinned numerical dependencies are
verified by engine/bootstrap.py; validation is not universal correctness.

This is a new immutable scoring release. No historical design, feedback, score,
controller or experiment is changed. Retrospective scores explicitly name the
measurement release and are not new CAD/FEM executions.

Integration: integration/prepared_app contains the narrowly patched controller
consumer and its score validation module for future deployments. They have not
been installed into the finished experiment or used to start another run.
