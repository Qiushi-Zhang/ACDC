# Evaluation workflow — compact model context, complete artifacts
1. Read the frozen task, eval and new protocol once. Initialize /workspace/submission
   with /checks/report_tools.py init. Keep a small check ledger with every criterion,
   source hash, evidence path, current conclusion and next action. Do not repeatedly
   print entire manifests, face lists, solver logs or raw webpages into context.
2. Run /checks/cad_inventory.py ONCE on the native file and ONCE on STEP. Save full
   inventories/face data/exported geometry under evidence/. It emits only a summary.
   Use /checks/compare_inventory.py NATIVE_INVENTORY STEP_INVENTORY OUTPUT_JSON to match occurrence IDs, volume, COM, bbox and inertia; investigate mismatches before
   reusing native measurements. Shared geometry supports mass/inertia, fit/retention,
   assembly, FEM boundary patches and slicing. Do not reimplement a CAD exporter.
3. Establish occurrence -> rigid group -> joint -> fixed structure mapping. Include
   output and every planet/carrier. Use /checks/rotation_support.py for rank checks,
   /checks/check_paths.py for conservative whole-path clearance. Reuse measured
   planes/cylinders/intervals across R1..R6 and A1..A5. A conservative collision
   bound that cannot prove clearance is not proof of collision: tighten geometry
   analytically using /checks/rotation_clearance.py for extruded planar profiles or record a specific missing certificate. Verify full-height extrusion and CAD/profile error bounds before applying its sectional certificate to whole parts. This helper covers the entire common motion period with a Lipschitz separation bound; it does not accept sparse samples as PASS. Do not repeat failed
   bounding approximations without changing the identified assumption.
4. Fetch each exact purchased product once; preserve full source with timestamp and
   hash, print compact dimensions only. Reuse fit measurements for BOM correspondence
   and AS/RS/FIT. Resolve inconsistent declarations with exported geometry and source.
5. Derive gear rates once; validate designer inertia_map or replace it. Run the
   supplied inertia helper and preserve map + inventory + certificate. No new solver.
6. Use /checks/batch_checks.py for independent finite commands (FEM parts, equivalent
   print copies, numeric certificates). It executes sequentially, logs to files,
   continues after failures, returns compact job summaries, and caches only exact
   declared command+dependency hashes with unchanged output hashes. Declare ALL
   relevant inputs and helper/version files. No reuse across different geometry,
   boundary conditions, loads, material, orientation or configuration. It never
   launches an AI model. Retain all logs; inspect only bounded error tails when needed.
   Batch success is not engineering PASS. FEM still uses fast_fem.py, same caps and
   watchdog; Bambu still covers every printed occurrence and existing orientations.
   No total 30-minute cutoff or cumulative-attempt budget is added.
7. Update structured check reports as each finishes. Write engineering reasoning
   once in each criterion and detailed certificate; reference it elsewhere. Call
   report_tools.py finish to generate score arithmetic, report tables and feedback.
   Add necessary limitations/next-design priorities to JSON before rendering; do
   not hand-retype identical tables or compress evidence archives. Keep plain files.
8. Before final response, run local validators/replay. Inspect all required statuses
   and actual evidence. Only format/arithmetic corrections follow final submission,
   never hidden engineering coaching. Missing evidence is a binary benchmark failure,
   openly distinguished from demonstrated geometry/strength failure. Never manufacture
   PASS just to meet deterministic-output wording. The controller logs true model
   token usage; compare measured cost after the run, not an assumed savings figure.

Commands (run FreeCAD only for CAD inventory; remaining helpers use python3):
PYTHONPATH=/opt/mechasent-runtime/usr/lib /opt/mechasent-runtime/AppRun python /checks/cad_inventory.py INPUT OUTDIR
python3 /checks/inertia.py INVENTORY VERIFIED_MAP OUTPUT_JSON
python3 /checks/batch_checks.py JOBS_JSON SUMMARY_JSON
python3 /checks/report_tools.py init /workspace/submission
python3 /checks/report_tools.py finish /workspace/submission

rotation_clearance.py SPEC OUTPUT_JSON accepts:
{"kind":"separate","a":{"points":[[0,0],[1,0],[1,1],[0,1]],
"center_xy_mm":[0,0],"rate":"1","profile_error_mm":0},
"b":{"points":[[5,0],[6,0],[6,1],[5,1]],"center_xy_mm":[5,0],
"rate":"-2","profile_error_mm":0},"max_evaluations":30000}
kind=contained means b must remain inside a's opening. This schema example is
synthetic and not gearbox geometry. Motion centers must be constant in the chosen
rigid reference frame; rates are signed rationals per common phase. Record the
frame/kinematics derivation. The helper does not infer the correct input geometry.
