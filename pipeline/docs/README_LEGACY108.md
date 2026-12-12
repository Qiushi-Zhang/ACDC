# Pipeline095: measured gear-transfer binding

This release links explicit gear_mesh declarations to the existing measured signed finite-flank contact route. It validates both signed contact inventories, unique semantic pair bindings, and exact emitted transfers. It does not add bonded joints, supports or change physical laws, loads, materials, tolerances, scoring or stage budgets.

Validation: 290 controller tests, six targeted test methods with invalid-inventory mutations, unchanged signed topologies for Astra090D1, Fable071D0 and Opus072D0, and full unchanged094D1 production replay. All17 criteria resolve; the other16 outcomes remain unchanged. Independent arithmetic audits cover all152 saved stress fields. Corrected offline D1 scores71.021626895309/100, infeasible; output PLA nominal utilization3.3425194439732215 and4.0150910079473725. This is a nominal fixed-resolution linear benchmark, not physical strength certification. Ambiguous or unsupported contact geometry remains an explicit error.

Original093 and094 results are preserved. Saved sourcing was reused; validation made zero API calls. See sibling outputs checking_validation_095/audit.json and REPORT.txt for exact source/input bindings and limitations.

## Previous release documentation (historical)

# Development pipeline093 — measured FEM connection coverage

Derived from091. The FEM compiler now builds finite internal bearing ports from
measured annular CAD surfaces when accepted deep-groove connections omit explicit
patches. It applies the existing translation-only law, and verifies semantic
connection/bearing inventory coverage before rigid readiness. Missing transfers
are evaluator errors, never fabricated physical failures.

Compatibility includes legacy rotational declarations, optional logical insert
IDs in bolted hardware lists, signed common-Z axes, arbitrary origins along the
axis, and centered rings with different widths using their measured overlap.
Existing explicit finite patches, other16 criteria, materials, eight anchors,
signed torque loads, nominal0.6mm mesh and all solver/score thresholds are retained.
No springs, artificial supports or rotational bearing locks are added.

Validation evidence is in
`outputs/mechascent_v2/zero_shot_supervisor_20261125/checking_validation_093`.
Consult its final REPORT.txt/audit.json for accepted scope; a development copy or
passing rigid screen alone is not proof of a complete valid FEM result.
Native geometry/coverage tests: `tests/native_bearing_093.py`, using the pinned
numerical runtime. Original091/090 remain immutable. No new designer experiment
is authorized or launched by this correction.

---

Inherited091 documentation follows for historical context.

# Pipeline091: direct geometry and independent billing uncertainty

This separate release retains the089 criteria, weights, design contract, evidence requirements, physics and stage limits.

Planet-axis periodicity compares ray intersections at the original angles and those same angles shifted by one measured tooth pitch. Both evaluations use the same actual STEP section segments. No interpolation of a sampled envelope is used. This avoids grid/tooth-count aliasing without adjusting the0.016mm acceptance limit. Ambiguous axes, nonperiodic teeth and missing coverage remain failures to certify. It does not certify gear mesh quality or strength by itself.

Provider output and billing completeness are separate. A completed, identifiable hosted-web item with missing or unpriced action metadata preserves the returned response, token usage and full cost reservation. accounting_uncertain.json explicitly records known token cost, known search cost and unknown items; estimated total is null. No fake action type, zero fee or exact settlement is invented. The original ledger remains UNCERTAIN and counts the full reservation against any configured cap. Known normal actions keep the existing settlement path. Invalid usage, model/effort mismatches, exceeded reserved tool count and unidentifiable/unfinished unknown items still error. Source evidence still needs actual URL provenance; omitted action metadata cannot create a citation or product match.

Kinematic LPs now share the existing residual-checked contact solver even when no distributed planar patches are present. This removes a raw-solver bypass. The existing bounded dual-simplex fallback handles an unknown solver status; accepted points must satisfy original equations/inequalities, and unbounded motion needs a verified recession ray. Constraints, numerical tolerances and genuine persistent errors remain unchanged.

For missing declared pressure angles, the existing coplanar measured-normal path remains exact. A connected faceted patch may have changing normals across its extent: the added path accepts only consistent normals on the geometrically nearest facet(s) to the nominal contact location, retaining the entire selected patch and distances in evidence. Conflicting equally near normals and unsupported nonplanar geometry remain gaps. No conventional pressure-angle default is introduced.

Validation evidence is maintained separately in checking_validation_091. Saved-response tests never contact a provider. Original089/090 remain immutable. No new hillclimbing run is launched by this release.
