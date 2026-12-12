FIXED FAST FEM PROTOCOL v2 — frozen before D0

Purpose: a repeatable, approximate printed-part stress benchmark at +/-1.91 Nm
output, not a prediction or certification of physical breaking torque. Determinism
means identical supplied mappings, meshes and loads give the same discrete test;
the published geometric adapter now constructs the nominal mappings without a per-design FEM mapping helper.

MODEL
Only printed PLA is deformable and scored. E=2000 MPa, nu=.35, isotropic solid;
allowables: principal tension12, principal compression20, maximum shear8 MPa.
Purchased hardware is ideal rigid transfer/support geometry. Ignore its failure,
thread stripping, insert pullout, preload, friction and efficiency. Threads are
smooth nominal cylinders; transfer into PLA uses actual insert outer seat/engagement,
not the nominal screw diameter. Integral printed pins remain deformable.
Do not alter CAD. Extract actual single solids as component STEP files. No teeth
removal, filled bores or invented mounting faces. Document nominal interfaces.

PRESCRIBED LOADS (NO ASSEMBLY CONTACT SOLVER)
Use the submitted nominal assembled position, not a phase sweep. Assume backlash
has seated; freeze ideal load sharing. No nonlinear closing of gaps and no bonded
gear mesh. Each gear mesh has one tooth pair carrying its mesh force. For each
fixed-ring/sun-input/carrier-output stage, i=1+Nr/Ns; Ts=Tc/i; Tr=Tc-Ts.
Work backward from Tc,last=1910 Nmm through both stages. At each stage, for n
identical planets and sun pitch radius rs, Ft=Ts/(n*rs), Fr=Ft*tan(alpha).
Use actual pressure angle; absent documentation use20deg and record this default.
Use actual pitch radii/tooth counts; do not assume the requested ratio is achieved.
Other planetary arrangements require an explicit equivalent static equilibrium
calculation, never an invented 16:1 load. Equal planet sharing is a nominal
assumption, not a worst-case bound. Tabulate gear forces, pin forces, carrier moments,
and housing/base reactions; vectors must satisfy per-stage force/moment balance.
An unresolved/unsupported load path is benchmark rejection, not a fracture claim.

Apply tooth forces to finite actual flank patches centered nearest the pitch-circle
intersection at the nominal CAD pose. Patch covers the actual axial tooth face
width and radial band of +/-0.5 module about pitch radius, clipped to that flank.
Identify exactly one loaded tooth/flank, disclose CAD face and box selectors and
actual selected area. Do not load both flanks or all teeth to dilute stress.
For the reversed sign, reverse the SAME frozen finite-patch nodal loads. This is a
linear signed-load surrogate, NOT a physical opposite-flank/backlash contact model;
record this explicit limitation. No automatic claim of worst rotational phase.
Use finite actual bearing, pin, shaft, bolt/insert or base interface patches for
other loads/restraints. Each part submodel clamps its intended load-exit attachment
patches and applies all remaining interface loads as equilibrated finite-area
forces/moments. This deliberately rigid local support is a benchmark assumption;
it does NOT model joint flexibility or exact bearing rotation. Never clamp unrelated
faces or the entire body, or apply a wrench on a clamped patch. State which true
joint freedoms the local surrogate suppresses. Its reaction must match the derived
load table within1%; clamping is not permission to invent a new load path.

COVERAGE AND COMPUTATION
Before solving save/hash analysis_setup.json: input CAD hashes, mapping to printed
parts, nominal assembled phase, stage equations/load table, interface selectors,
reuse symmetries, assumptions and coverage. Load-bearing printed gears, carriers,
pin bases, housing/base, input coupling and output flange must be accounted for.
Repeated identical geometry and loading may reuse one solve only with a documented
rigid-transform/symmetry mapping. Covers/spacers outside the torque path may be
excluded with an explicit load-path argument. No positive score for a single gear
check while the remaining load path is undocumented.
Use ONLY /checks/fast_fem.py spec.json output_dir for structural numerical solves.
Use /checks/cad_inventory.py with FreeCAD for extraction/face metadata if useful.
Spec schema: step (absolute path), fixed_patches (surface selectors), loads (selector,
force_N[3], moment_Nmm[3], moment_center_mm[3]). Selectors intersect box[min,max],
plane{point,normal,tolerance_mm}, cylinder{origin,axis,radius_mm,tolerance_mm,
axial_range_mm}. Units mm,N,MPa. No point force/couple singularities.
Helper performs Gmsh tet4, nominal h=.8mm, coarsening to1.2 then1.8 only if caps
exceeded; maximum12000nodes/60000elements perpart. No refinement or convergence
search: this is a fixed-discretization screen. Coarsening and error are disclosed.
It checks connected mesh, degenerate elements, two signed linear CalculiX results,
complete Gauss stresses, reaction equilibrium<=1%, small displacement<=5%span.
Max element stress is used; no percentile averaging/deleting inconvenient peaks.
A component solver attempt gets150seconds to stop a runaway process; diagnose a
specific error and retry using the same physical model, retaining every attempt.
Aim to complete the FEM portion within30minutes by using these simplified models
and mesh caps. This is a performance target, NOT a hard FEM deadline and NOT a
whole-evaluation deadline. There is no12-attempt or900-second aggregate cutoff.
Do not stop at30minutes merely because time has elapsed. Complete assembly,
manufacturing, numerical interpretation and reports. The separate emergency
whole-evaluation resource allowance is27000seconds/5M effective/80M gross tokens;
finish as soon as evidence and reporting are sufficient rather than using it up.
No custom contact code, nonlinear solves, phase/refinement sweeps or capacity search.


BINARY ACCEPTANCE
HC-05 PASS(6.2) only if all required printed load paths have valid passing certificates
at the target1910Nmm output equivalent, in both signed cases. One valid component
allowable exceedance establishes model FAIL(0); stop FEM immediately and finish
other checks. A missing load path, invalid solve, cap or timeout also rejects this
benchmark(0), with finding_code=benchmark_rejection and specific error evidence;
physical/model strength verdict remains null, never invented. This rule gives a
binary score; it cannot make solver failure into evidence that hardware breaks.
Report limited physical validity honestly: fixed mesh, frozen pose, ideal load
sharing/supports, no contact pressure accuracy, isotropic PLA, no print defects,
creep/fatigue, thermal effects or experimentally calibrated material variation.
Preserve spec, STEP hash, mesh, input deck, raw dat/log, result.json and load table.

Static load setup clarification — prospective medium cohort
This is a locked-output, base-supported nominal test driven at the input. The
load target is 1910 Nmm at the output; input torque is 1910 divided by the verified
overall ratio (119.375 Nmm only when the actual ratio is 16). Stage loads remain
Ts=Tc/i and Tr=Tc-Ts, with motor-stator reaction included in the base reaction.
Use the existing component submodels: each clamps only its actual load-exit
interface and receives finite-area loads at its other interfaces. Base and output
are external supports of the test, not permission to freeze every printed part.
No torque is applied solely to its clamped patch. Force transfer between the tooth
plane and the contact patch preserves the local force AND moment. Evaluate the
same nominal pose with both signed linear load directions; no motion simulation
or phase sweep is introduced. This clarification does not change old results or
the existing stage-load equations, material limits or numerical budgets.


PROSPECTIVE v16 STATIC TRANSFER MODEL — overrides older mapping instructions
1. Measure actual hash-bound mating-face pairs without restricting the neighbor
   to purchased hardware. Printed-to-printed interfaces are valid candidates.
   Cylindrical seats use their actual common axial interval; trimmed surfaces
   require a full-circumference certificate on that interval. Planes require
   opposed normals and positive overlap, with a nominal gap at most 0.05 mm.
   Cylindrical nominal diametral mismatch is bounded by 0.16 mm. These are
   mapping screens, not fit, rigidity or load-capacity certificates.
2. Solve six static equilibrium equations for EACH CAD body. Apply the verified
   stage gear forces, motor input/stator torques and 1910 Nmm output reaction.
   Measured intended seated joints provide declared nominal freedoms conditionally;
   independent RS/FIT/SRC checks still decide whether the attachments are adequate.
   Never use the static equilibrium solution itself to certify bearing support.
3. Equal nominal planet sharing remains. Redundant joint reactions use minimum
   sum of squared forces and squared moments/10 mm; this is an explicit equal
   scaled-compliance allocation, NOT measured joint stiffness or a worst case.
   Save per-body balance and every interface wrench. Unbalanced bodies are missing
   load-path evidence, not fracture. No hidden numerical stabilization is allowed.
4. Select the nearest connected compressive actual tooth flank at the nominal
   pitch point. Load the finite +/-0.5-module radial band and actual axial overlap.
   Require the ENTIRE selected mesh facet inside its allowed contact extent.
   Preserve force AND moment at every transfer. Empty or overlapping load/support
   patches are unresolved; never move a load to an arbitrary face to obtain PASS.
5. Component clamp policy: output uses measured output insert seats; housing/base
   uses declared actual mounting faces; planets use actual bearing seat patches;
   remaining transferring parts clamp measured upstream (positive torque) interfaces
   in the positive nominal load case, loading their other nonzero transfers.
   This explicitly suppresses local joint compliance. It is a component stress
   benchmark, not a full contact/assembly simulation. Reverse the same nodal load
   for the second linear sign, not a separately simulated tooth phase.
6. Bodies with ZERO solved interface wrench and no gear load are explicitly
   excluded from this nominal torque case. This does not excuse their attachment,
   retention, assembly or manufacturing requirements. All nonzero printed load
   paths must have valid component solves before HC-05 receives points.
Material limits, mesh sequence, node/element caps and 150 s per component remain
unchanged. A capped mesh/solve reports the body and limit as missing evidence.
Source identity, assembly rules and old cohort results remain separate and unchanged.
