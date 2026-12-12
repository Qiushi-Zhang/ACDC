# Typed programmatic pipeline129

Status: READY_FOR_SUPPORTED_SCOPE after offline validation and personal CAD/field review.
Read RELEASE_READINESS.json and docs/VALIDATION129.json. A paid campaign still
requires separate authorization. This is a new scoring
and mechanical-model version; original108 and experiments remain unchanged.

Mechanical evaluation is deterministic. The only evaluator model session is
SRC-01 sourcing, using the existing focused public-web session and its evidence,
usage, cost and noninterference audits. A mechanical code/capability error cannot
invoke an interpretation or repair model. The design agent is still a design
agent; this restriction concerns evaluation.

The exact registry is generated into designer_packet/typed_registry.json from
vendor/release044/evaluator/engine/typed_registry.py. Read
STRICT_TYPED_CONTRACT129.txt and the schemas before designing. The same public
packet is delivered in full and must be acknowledged before design tools unlock.

Bodies carry an explicit class and manufacturing provenance. Features bind to
STEP faces and hash. Connections carry exact registered physical realization,
relation and motion fields. Names are opaque IDs. Ball bearings have only two
rings, explicit owners and both-direction axial-retention references. Their
published nominal internal law is revolute in both support and FEM. This is a
new idealization, not a claim that real ball bearings have infinite tilt stiffness.

Only printed bodies get elastic meshes and stress fields. Purchased/supplied
bodies remain in the coupled load-transfer problem. No independent-body
clamping or arbitrary torque division is allowed. Positive-gap contact carries
no force. The stress metric remains nominal linear seated contact, not a general
nonlinear contact/physical safety certification.

Supported category: two coaxial common-world-Z spur planetary stages, variable
planet population, complete declared straight translation assembly paths at
fixed CAD orientations, registered tool/fastener/material/fit and mounting
models. Unknown mechanical types and unsupported declared trajectories fail
strict preflight explicitly. Geometry-kernel, numerical and implementation
errors remain distinct from design failures. A justified dependency policy zero
is a resolved benchmark result with null unmeasured physical quantities.

Weights total100. FR-04=3 and FIT-01=3; released6.65 points add0.95 each to FR-02,
MF-01,SRC-01,SO-MASS,SO-DIAMETER,SO-HEIGHT,SO-INERTIA. Feasibility conditions remain.

Credential-free commands from this directory:

    python3 -m mechascent verify
    python3 -m mechascent.typed_cli /absolute/path/to/submission
    python3 -m mechascent doctor --runtime /absolute/path/to/runtime.json

The experiment configuration is config/typed-astra-low-129.json (D0 plus four
revisions, LOW designer and HIGH sourcing). It does not start a run. Existing
CLI plan/evaluate/run commands require explicit paths and the pinned runtime.
No secrets are shipped. Keep the source, runtime, inputs, evidence and usage
receipts bound; do not edit a running experiment.
