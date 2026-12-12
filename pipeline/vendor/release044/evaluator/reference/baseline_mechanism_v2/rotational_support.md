# RS-01 — bearing-supported rotation and nominal freedom from rubbing, v1

This is a binary hard feasibility constraint, additional to the unchanged 100-point
rubric. It is not a measured friction, efficiency, noise, speed-ripple, bearing-life
or physical smoothness test. Use exact nominal submitted geometry, the existing
assembly fit rules and the same ideal purchased-hardware assumption as the torque
test. Do not simulate friction, rolling-element contact, preload contact, fatigue,
or a new nonlinear system. Do not require missing supplier load ratings. No new
operating speed, duty cycle or external load is assumed. Never infer smoothness
from a successful static FEM solve.

## Design requirement (visible to both agents)

Prospective documentation revision bearing-attachments-20261118: use the required
per-ring attachment table and existing connection fields specified in
mechanism_submission.txt. Include the securing connections for separate retainers,
not just their names. This makes attachment intent explicit; it does not change
the support assumptions below or imply an unsupported arrangement is verified.

Every load-bearing relative rotation must use purchased rolling-element bearings.
Identify the input, intermediate carriers, every individual planet and final
output, grouping only components that are rigidly fixed together. Planet bearings
do not support the carrier relative to the housing. Gear-tooth contact, gravity,
printed sliding journals, incidental faces and equal planet loading cannot replace
bearing supports. Normal tooth contact is exempt; other intended sliding support
interfaces are not. Fixed printed adapters/sleeves are allowed.

Model bearings at least as distinct inner-ring, outer-ring and protected internal
envelopes, with correct nominal bore/OD/width, axis and installed location. Detailed
balls, cages, threads and supplier STEP are unnecessary. Model the actual shafts,
seats, spacers, shoulders and retainers; identify which member owns each ring and
which interfaces prevent ring creep, shaft translation and unintended rotation.
Do not assert that a press fit is the only valid retention method: a verified split
clamp or other positive retention is allowed. A clearance cylinder alone is not a
rigid ring attachment. Apply the existing nominal press-fit installation screen.

Provide rotational_support.json containing an occurrence inventory, rigid groups,
all relative-rotation joints, bearing instances/ring ownership, support plane
positions, axis/datum, fits, axial retention in both directions, anti-creep method,
nominal running clearances, CAD face references, load/reaction paths and section
view paths. Include support_sections/ with readable section views. Assembly steps
must install the bearings and retainers with accessible tools. Purchased-bearing
dimensions and declared type must agree with the submitted BOM/source reference;
exact SKU ratings/life remain outside this nominal pilot.

## Frozen nominal support model

The evaluator independently reconstructs and checks the inventory from CAD/BOM and
kinematics; the designer's table is not ground truth. Missing documentation can be
reconstructed without changing geometry. Every moving load-bearing occurrence must
belong to a checked rigid group. Enumerate every planet instance; equivalence reuse
needs an explicit geometric transform and identical ring/seat/support conditions.

A supported revolute joint must suppress the five unwanted rigid-body motions and
leave rotation about its own axis free. Use /checks/rotation_support.py rank on the
evaluator's CAD-derived support spec. It implements the following fixed idealization:
- Ordinary radial bearings (including single-row deep-groove) provide two radial
  constraints at their documented center plane. A locating bearing with actual
  retention provides one bilateral axial constraint; floating bearings do not.
- Two distinct radial support planes plus bilateral axial location control tilt.
  A single ordinary bearing does not receive unquantified moment capacity credit.
- A double-row angular-contact, four-point-contact or crossed-roller bearing may
  provide ideal tilt restraint if its declared purchased type, ring retention and
  CAD envelope agree. Double-row geometry must fit its stated row spacing. These
  are explicit ideal type assumptions, not a bearing strength/life prediction.
- The supplied motor rotor has ideal internal radial/axial/tilt bearing support.
  It may support a rigidly attached input group. It cannot support an independent
  carrier or planet across a gear mesh or a coupling that permits the relevant
  translation/tilt. Do not inspect unprovided motor internal CAD or grade its
  mounting thread engagement; motor mounting validity remains explicitly excluded.

All radial planes used in one revolute support must be coaxial within 1e-5 mm and
1e-7 radians in nominal CAD. Use local dimensionless twist coordinates in the
helper, with support-plane spacing normalized by the maximum absolute plane
coordinate or 1 mm. Rank uses SVD tolerance 1e-9. Separation <=1e-5 mm does not count
as two planes. Ring-seat contact must have positive area, actual axial stops must
exist in both directions at the locating support, and support chains must end at
the housing, supplied motor or a separately supported carrier. No circular or
gear-mesh-only support chains. The helper does not replace these CAD checks.

## RS-01 evaluation certificate

Write rotational_support_result.json with method=nominal-bearing-support-v1,
status PASS/FAIL, finding_code, checks R1..R6, joint_results, occurrence_coverage,
evidence_files and limitations. Each R check and each joint must have PASS/FAIL,
finding_code, measured evidence and references to actual files in the report.

R1 coverage: independently enumerate the rotating groups and joints; cover input,
both stages' individual planets, intermediate carrier and output, plus any other
relative rotation actually present. Group membership and quantity must match CAD.
Each joint lists rotating and support groups, bearing IDs and ring owners. Resolve
the support dependency graph to fixed structure. Omitted/unsupported joints fail.

R2 bearing interfaces: actual rolling-element bearing arrangement at every joint;
no printed plain bearing, gear mesh or rubbing thrust face used as support. Check
ring contact patches, bore/shaft dimensions, outer seats and anti-creep attachments.
Part names or bearing counts alone cannot pass. Protected internal envelopes may
not be occupied by spacers, retainers or other non-bearing geometry.

R3 support/retention: run the rank helper once per unique verified support spec,
preserve spec + result and refer to both in each joint. Verify the CAD assumptions
behind every constraint, rigid coupling and bilateral axial retention. A rank-5
matrix built from nonexistent seats is not valid evidence. Record support-plane
spacing, radial/axial location and load paths under both torque signs. Existing
torque analysis supplies loads; do not add a separate purchased-bearing failure test.

R4 fit/alignment: quantify fit and spacer stacks, both ring attachments, coaxiality
and positive running gaps. Axial accommodation is explicit where two supports
would otherwise force incompatible spacing. No unmodeled preload or tightening
through relatively rotating rings. Freeze nominal dimensions; do not tune tolerances
after finding an interference. Existing manufactured intervals, if explicitly
supplied, must be honored; otherwise nominal CAD only, with robustness excluded.

R5 no unintended rubbing/binding at support interfaces: enumerate all potentially
touching relatively moving non-tooth pairs, including axial faces, screw heads,
washers, bearing seals/shields and retaining hardware. Show positive separation
>1e-5 mm using CAD section/radial/axial interval or conservative swept-envelope
bounds over their whole relative revolution (including planet orbital motion).
Rigidly attached pairs, intended ring-seat contact and bearing internal rolling
contact are explicitly classified exemptions, not hidden collision waivers. Only
actual tooth flank contact patches are the normal gear-contact exemption; gear
side faces/hubs are not exempt. Static pose or a few animation frames cannot pass
a whole-rotation claim. Prefer analytic axisymmetric/radial/axial bounds; do not
develop a dynamics/contact solver or launch a sampled FEM phase sweep. A conservative
bound that overlaps is inconclusive, not proof of collision: tighten the geometric
bound if straightforward, otherwise FAIL/missing_evidence. This gate does not add
tooth-contact-ratio, transmission-error, measured friction or lubrication scoring.

R6 installation: stateful assembly proves bearing access, correct ring-loaded
installation and retainer tightening without loading rolling elements or rubbing
the relatively rotating ring/seal. Reuse AS-01 evidence. Installation tools can be
evaluator-authored only under the existing assembly rules; final design parts may
not be added. Clamping/press-fit assumptions must match the installed geometry.

RS-01 PASS requires all R1..R6 and all joints PASS with complete coverage and
successful rank certificates. A missing/invalid certificate gets FAIL with
missing_evidence or benchmark_rejection, not an invented physical failure. An
actual geometric defect gets demonstrated_failure. Incomplete designs retain total
score zero and RS-01 FAIL under the existing preservation policy; useful partial
checks belong in diagnostics. Save partial findings early; finish after sufficient
evidence. Feedback must identify failing joints/parts and measured reasons.

## Scope/provenance

This gate was added at the user's request after discussion in chat
01a1d657-990f-7880-be2f-dbfa2c36c684. Its final request was bearing-supported
construction rather than friction simulation. Support idealizations and numerical
tolerances above are benchmark conventions, not universal physical guarantees.
Bearing arrangement terminology: SKF Rolling bearings, B.2:
https://www.skf.com/binaries/pub12/Images/0901d196802809de-Rolling-bearings---17000_1-EN_tcm_12-121486.pdf
Installation force guidance (load the interference-fit ring, not the rolling elements):
https://www.nsk.com/eu-en/tools-resources/technical-services/mounting-tools/


## Machine-readable examples (replace with CAD-derived values)
Support spec:
```json
{"joint_id":"output","supports":[
 {"bearing_id":"B1","type":"single_row_deep_groove","z_mm":0,"bilateral_axial_location":true},
 {"bearing_id":"B2","type":"single_row_deep_groove","z_mm":6,"bilateral_axial_location":false}]}
```
The support helper's permitted types are radial, single_row_deep_groove,
angular_contact, double_row_angular_contact, four_point_contact, crossed_roller,
and motor_internal. A double_row_angular_contact entry also supplies row_spacing_mm
and width_mm. A single angular_contact support does not by itself provide bilateral
axial location; only an opposed retained arrangement does. Do not declare that flag
true for a physically unidirectional support.

Certificate structure (each evidence path is relative to the report directory):
```json
{"method":"nominal-bearing-support-v1","status":"PASS","finding_code":"verified_pass",
 "checks":{"R1":{"status":"PASS","finding_code":"verified_pass","evidence":"Actual inventory audit..."},
           "R2":{},"R3":{},"R4":{},"R5":{},"R6":{}},
 "joint_results":[{"joint_id":"output","status":"PASS","finding_code":"verified_pass",
  "evidence":"Actual measured support/clearance findings...","occurrences":["OUTPUT"],
  "bearing_ids":["B1","B2"],"ring_owners":{"B1":{"inner":"OUTPUT","outer":"HOUSING"}},
  "support_path":["OUTPUT","B1/B2","HOUSING","BASE"],
  "support_spec":"evidence/rotation/output_spec.json","support_result":"evidence/rotation/output_rank.json",
  "evidence_files":["evidence/rotation/cad_audit.json"]}],
 "occurrence_coverage":{"moving_load_bearing_occurrences":["OUTPUT"],"covered_occurrences":["OUTPUT"],"complete":true},
 "evidence_files":["evidence/rotation/cad_audit.json"],"limitations":["Nominal model, not physical smoothness"]}
```
Fill all six checks and all actual joints, not just this illustrative output joint.
