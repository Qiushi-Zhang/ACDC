# Improved v1 — frozen additions and reusable evaluation workflow

These rules apply to this experiment only. The designer receives this public
specification; it does not supply prior designs, scores or solutions. Existing
functional, torque, assembly, manufacturing and RS-01 requirements remain.

## Objective and score
100 points: FR 27; HC 31; assembly 10; manufacturing 10; mass 4; diameter 4;
height 4; output-equivalent inertia 10. SRC-01 and FIT-01, like RS-01, are mandatory
zero-point feasibility gates. Rank feasible first, then higher score.
Mass = 4*clamp((281-M)/150); diameter = 4*clamp((70-D)/14);
height = 4*clamp((50-H)/19.3). Inertia = 10/(1+J/0.0001), J in kg m².
Each FR criterion is 9 points; each HC criterion is 6.2 points. Their mandatory feasibility meaning is unchanged.
The reference 0.0001 is a frozen scoring scale, not a physical safety threshold.
Small inertia cannot compensate for an unbuildable or unsupported design.

SO-INERTIA is the nominal rigid-body kinetic-energy-equivalent inertia at the
output: kinetic energy = 0.5*J_output*omega_output². Include every moving gear,
carrier, shaft, output member and attached hardware. Include planet orbit AND
absolute gear spin, and spinning rings of purchased bearings. Exclude supplied
motor internals and external payload. Fixed components contribute zero.
Report individual gear polar inertias, gears-only reflected inertia, and total
output-equivalent inertia separately. Do not confuse output member inertia with
the total reflected drivetrain inertia. This predicts neither friction nor losses.

Use exported CAD volume, center of mass and full inertia tensor, in world axes.
Nominal densities are from materials.json; solid PLA is 0.00124 g/mm³. Do not
execute the designer build.py. Verify native and STEP occurrence geometry agree.
The helper accepts parallel rotation axes along world Z, with explicit signed
absolute spin speed and orbit speed divided by output speed, local axis XY and
output axis XY. The two-stage planetary task admits this representation. If the
CAD coordinate axis differs, rigidly transform an analysis copy and record it.
No original geometry may change. Kinematic rates must be independently derived
from tooth counts and rigid connections, not accepted from designer claims.

For each occurrence let C be its COM, A its local spin-axis position, O the output
axis. J contribution in g mm² is I_COM,zz*s² + m*(o²*|A-O|² + s²*|C-A|²),
plus 2*m*o*s*(A-O)·(C-A) ONLY if signed s=o. This is the analytic average over
relative phase for unequal rates, not a phase sweep. Divide by 1e9 for kg m².
For a fixed-axis eccentric member use A=O and o=0. Uniform body rotations are
represented by s=o with A arbitrary. Motor/fixed exclusions must be explicit.

One native CAD solid per occurrence is inventoried once. Every occurrence must
have exactly one motion-map record; its allocations sum to one. Bearing rolling
internals/seals may be represented by a declared solid envelope and allocated
50% to each ring's motion for this NOMINAL proxy; do not invent a bearing mass or
claim a detailed rolling-element inertia prediction. Keep the same rule for all
iterations. Rings get their actual owner's motion. Report this approximation and
any CAD-vs-catalog mass discrepancy. Other parts have one full-mass allocation.

Designer supplies inertia_map.json as an initial hypothesis. Evaluator creates a
verified map and independently derives rates with evidence. /checks/inertia.py
computes the certificate; controller replays it. A complete certificate is required
for SO-INERTIA PASS (measurement verified, no upper-inertia pass threshold).
Missing/invalid evidence receives zero with an explicit reason, never fake data.

## SRC-01 — purchase BOM and source correspondence (hard gate)
Both bom.csv and purchase_bom.csv are required. bom.csv retains one row per CAD
occurrence and its existing columns. Every nonprinted, nonsupplied occurrence
must map to a real purchasable unit, including bearings, shafts, screws, inserts,
retainers, washers and permanent assembly accessories. No hypothetical custom
machined purchased parts. The motor is supplied but must still be listed.

purchase_bom.csv columns:
item_id,description,supplier,sku,variant,quantity,occurrence_ids,source_url,source_evidence
quantity is an integer count of purchasable physical units. occurrence_ids is a
semicolon-separated list. A bearing's multiple CAD ring/core solids map to the
same physical bearing unit, not three purchased bearings. Explain this grouping.
For repeated products use one row per physical unit with quantity=1, OR an aggregate
row whose quantity is the number of physical units. Include a unit-to-solids map
in procurement_notes.md for any multi-solid purchased units.

Amazon or McMaster-Carr only for added components. Use an exact product/part URL
and the selected SKU/ASIN, size and variant; generic storefront/search links do
not qualify. Every corresponding bom.csv source_url must link that same product.
The supplied motor may use supplier=supplied and leave source fields blank.
Save actual retrieved product-page/drawing evidence under sources/ with URL,
retrieval time, content hash and dimensions for the selected variant. A designer
claim or an invented product-page transcription is not source evidence. The web
broker saves retrievals under /workspace/references: copy relevant files, not
unrelated research, into the submission. Do not invent links or stock status.

Evaluator audits every purchased-unit mapping, quantity, link, identity, variant,
and critical CAD dimensions against a retrieved exact product listing/drawing.
Retrieve once per unique product and cache the raw source and provenance. Designer
snapshots can aid lookup but must be independently corroborated by evaluator
retrieval. Retrieval failure is missing evidence, not proof the part is unavailable.
Record a FAIL with a precise missing-evidence reason if it cannot be corroborated;
continue other independent checks. Exact live delivery dates are reported as
unverified unless actually evidenced, not an extra hard gate. Nominal simplified
bearing internals/thread cylinders remain allowed; mating envelope, flange, width,
bore, shoulder, screw head and thread lengths must correspond to the real part.
A helical insert requires the product's compatible prepared hole/STI tap process;
labeling a small cylindrical hole 'press-fit insert' cannot establish compatibility.

procurement_result.json must contain method=linked-purchase-bom-v1, status,
finding_code, complete_occurrence_coverage, all purchased occurrence IDs and
item_results with status, finding_code, description, source_url, sku, quantity,
occurrence_ids, unit_groups, dimensional_checks, evidence_files. unit_groups is a list of lists of occurrence IDs, one list per physical purchased unit; its length must equal quantity and its flattened IDs must match occurrence_ids. Each dimensional check records
CAD value, catalog value/tolerance, units, status and evidence. Include source
snapshots/provenance in evidence_files. Whole gate PASS requires complete coverage
and every item verified. Mechanically checked links/mappings alone are insufficient.

## FIT-01 — nozzle-aware fits and entry geometry (hard gate)
Use 0.4 mm nozzle, 0.16 mm layers. No universal 'subtract 0.4 mm' rule: nozzle
width is not the printer's measured dimensional error. For each fit wall/bore/
shaft/seat document the target mating dimension, intended clearance/interference,
signed CAD allowance, whether it is radial or diametral, and assumed print error.
Apply offsets to actual CAD walls/bores as needed; preserve enough printable wall
thickness after the offset (nominal minimum 0.8 mm, two 0.4 mm extrusion widths,
for a structural fit wall). Explicit zero compensation requires justification;
nominal fit/interference itself must still be modeled. Distinguish CAD allowances
from slicer compensation; never apply the same correction twice. The benchmark
checks nominal CAD plus the declared allowance; unmeasured printer error remains
a physical calibration limitation, not a silently certified tolerance.

Each press-fit entry needs a real lead-in chamfer, taper or fillet on the inserted
part or receiving seat, leaving a positive-length final seating land. Measure and
cite the edge geometry. Nonzero radius or axial taper/chamfer length must be at
least one layer (0.16 mm); a taper/chamfer must also have a positive radial relief.
An omitted lead-in, sharp unrelieved entry, insufficient wall or zero seating land
fails. Use fit_table.json with one record per actual interface including occurrence
and face IDs, nominal mating dimensions, CAD dimensions, signed offsets and units,
clearance/interference range, wall thickness, entry type and dimensions, seat land,
retention method, preparation/installation operation, and calibration assumptions.
Press-fit radial grip alone does not prove bilateral axial retention; evaluate
actual stops/retainers/fit holding capacity under RS-01 and assembly.

fit_result.json method=nozzle-aware-fit-v1 contains status, finding_code,
complete_interface_coverage, interface_results and evidence_files. Interface
results include measured geometry, tests/statuses and evidence. Cover running,
sliding, bearing, press, insert and screw-seat fits; intentional tooth contact is
handled by the gear check. Cross-reference AS-A4, RS-R4/R6 and manufacturing;
reuse measurements without awarding PASS merely from design prose.

## Bearing support and axial retention
Every moving/rotating group, explicitly including the OUTPUT and both carriers,
needs a genuine bearing support path to fixed structure. Planet-to-carrier
bearings do not by themselves support a carrier/output to the housing. Preserve
RS-01: ring ownership, sufficient radial/tilt support, bilateral axial retention,
no unintended rubbing over motion, and a realizable installation sequence. The
only unconstrained DOF for a revolute group is its intended rotation. A floating
secondary bearing is allowed if the group as a whole is axially located. Friction
coefficient, measured smoothness, running torque, fatigue and physical calibration
are not certified by these nominal geometry/constraint checks.

## Evaluation efficiency without reduced coverage
Read /inputs/evaluation_workflow.md. Shared helper outputs and numerical evidence
are reusable, but independent geometry/kinematic/source validation is still your
responsibility. Complete every independent check even if another fails. Use
PASS or FAIL with a precise verified_pass/demonstrated_failure/missing_evidence/
benchmark_rejection explanation. A missing certificate is never a physical failure.

## Machine-readable examples (illustrative schema, not a design solution)
inertia_map.json:
{"output_axis_xy_mm":[0,0],"occurrences":[
 {"instance_id":"example_gear","category":"gear","material":"PLA",
  "allocations":[{"fraction":1,"spin_per_output":1,"orbit_per_output":0,
   "axis_xy_mm":[0,0],"motion_evidence":"Derivation path and rigid connection"}]},
 {"instance_id":"example_fixed","category":"fixed","exclusion_evidence":"Fixed to base"}]}
Include ALL actual CAD occurrences; category choices are gear/carrier/shaft/output/
hardware/bearing_ring/bearing_internals/fixed/supplied_motor. Density material keys:
PLA, steel, aluminum, brass. No arbitrary mass multipliers.

inertia_result.json additionally names relative evidence files: inventory,
motion_map, certificate, kinematic_derivation_evidence; sets kinematics_verified
and cad_step_correspondence_verified only after independently checking them.
Put J_output_kg_m2 from the replayed certificate into eval_result.measurements.
All three new reports carry method, status, finding_code, reason, evidence_files.
Each sourcing item has retrieved_sources:[{url,retrieved_at,retrieved_by:"evaluator",
file,sha256}]; each refers to a genuine preserved retrieval. All file paths are
relative to the evaluator submission folder, not the designer workspace.
fit_result has interface_inventory (IDs) and interface_results, each with
interface_id,status,evidence,tests:[{status,evidence}],measured_geometry:{
cad_dimension_mm,target_dimension_mm,signed_cad_offset_mm,offset_basis,
wall_thickness_mm,press_fit,entry_type,entry_dimension_mm,radial_relief_mm,
seating_land_mm}. Non-press entries may omit entry fields. CAD dimensions, target
and offset must refer to the same declared radial/diametral/axial basis.
