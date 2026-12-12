# Verified CAD seat origins and corrected continuation

`measured-seat-origin-v1` makes an explicitly identified, independently measured
interference-fit cylinder pair authoritative for the point on its seat axis.
The old implementation already built the nominal support rows from this point,
but first rejected a discrepant redundant declared point. The new implementation
records the old declaration, exact original faces, measured axis/origin and offset.
It does not claim all discrepancies are rounding, change CAD, search for another
face, widen a physical tolerance, or add constraints. Direction, actual
coaxiality, engagement, coverage and diametral-fit checks still apply.

The policy applies only to these explicitly bound seats. It does not automatically
reinterpret bearing, motor, load or query frames. Existing precise seat evidence
is unchanged. New source and results never overwrite old releases/submissions.

Validation: 594 distinct isolated CAD tests passed (the existing 23 historical
fixture exclusions remain); 127 controller tests passed. The unchanged Sonnet049
D1 replay verifies 44 seats/18 bearings and records ten origin discrepancies.
Independent original-BRep checks confirm all ten and a later CARRIER1/PLANET2_1
collision of 0.00012729746002693355 mm³. This clears the metadata blocker, not the
actual design or all downstream criteria. The replay retains 11 decided and six
unresolved criteria, with no invented stress or total score.

The independent audit exactly compares 73 unaffected obligations. Assembly-tool
checks retain their 730 semantic populations and exact negative witnesses; their
positive evidence order varies. Manufacturing retains all 11 occurrence decisions;
measurement hashes and fresh slicer auxiliary extrusion lengths differ. These
differences are retained, not claimed bitwise identical.

`plan` / `run --previous-run PATH` supports explicitly authorized corrected
continuation at a later design index. It verifies terminal status, exact original
inputs/reports/config and preserves all prior evidence. Only earlier admission
zeros may be carried with their original release provenance; measured old-release
scores cannot silently enter a new-release comparison. The failed design is
re-evaluated without repeating its designer stage, then only the originally
configured remaining revisions can run. Model, effort, caps and iteration count
cannot change through this option. The existing evaluator-error stop rule still
applies. No new score or continuation beyond an unresolved evaluation is implied.

Known limits: other unsupported geometry and the original FEM flank-normal
limitation remain. Offline validation is not universal live-model acceptance.
