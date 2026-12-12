"""HC-03: actual solid containment, independent of a diameter estimate.

Contract: assembled mm coordinates, shaft axis global Z through (0,0),
diameter <=70 mm and axial span <=50 mm including the prescribed motor.
The existing 1e-6 mm comparison allowance applies to DIAMETER and HEIGHT.
OCC operations use the pinned kernel's native CAD precision; no fuzzy Boolean,
shape repair, tessellation, or volume-percentage exemption is used.
"""
import math

METHOD = 'assembled-solid-envelope-v1'
DIAMETER_MM = 70.0
HEIGHT_MM = 50.0
COMPARISON_ALLOWANCE_MM = 1e-6
RADIUS_LIMIT_MM = (DIAMETER_MM + COMPARISON_ALLOWANCE_MM) / 2
MOTOR_Z_MM = (0.0, 30.7)


def check_shape(shape):
    """Measure one whole occurrence. Bounding boxes can prove IN, never OUT.

    A nonempty valid solid difference proves a radial violation. A residual
    lacking a positive-volume solid is inconclusive, not physical failure.
    """
    result = dict(method=METHOD, radius_limit_mm=RADIUS_LIMIT_MM,
                  status='ERROR', diagnostic_kind='evaluator_error')
    try:
        if shape.isNull() or not shape.Solids or not shape.isValid():
            return dict(result, reason='Invalid or absent solid geometry',
                        diagnostic_kind='invalid_geometry')
        volume = float(shape.Volume)
        if not math.isfinite(volume) or volume <= 0:
            return dict(result, reason='Nonpositive or nonfinite solid volume',
                        diagnostic_kind='invalid_geometry')
        b = shape.optimalBoundingBox(False, False)
        bounds = [[b.XMin, b.YMin, b.ZMin], [b.XMax, b.YMax, b.ZMax]]
        if not all(math.isfinite(v) for row in bounds for v in row):
            return dict(result, reason='Nonfinite assembled geometry bounds')
        if any(bounds[0][i] >= bounds[1][i] for i in range(3)):
            return dict(result, reason='Degenerate solid bounds')
        result.update(bbox_mm=bounds, volume_mm3=volume,
                      solid_count=len(shape.Solids))
        corner_radius = max(math.hypot(x, y) for x in (b.XMin, b.XMax)
                            for y in (b.YMin, b.YMax))
        if corner_radius <= RADIUS_LIMIT_MM:
            return dict(result, status='INSIDE', diagnostic_kind='verified_containment',
                        proof='entire-axis-aligned-box-inside-cylinder',
                        reason='Whole occurrence bounding box lies inside radial limit')
        import FreeCAD as A
        import Part
        # Extend axially so this Boolean decides radial containment only.
        pad = max(1.0, (b.ZMax - b.ZMin) * .01)
        cylinder = Part.makeCylinder(RADIUS_LIMIT_MM, b.ZMax-b.ZMin+2*pad,
                                     A.Vector(0, 0, b.ZMin-pad))
        outside = shape.cut(cylinder)
        if not outside.isValid():
            return dict(result, reason='CAD difference returned invalid topology')
        v = float(outside.Volume)
        if not math.isfinite(v) or v < 0:
            return dict(result, reason='CAD difference returned invalid volume')
        result.update(proof='whole-solid-minus-limit-cylinder', outside_volume_mm3=v,
                      residual_faces=len(outside.Faces), residual_edges=len(outside.Edges),
                      residual_vertices=len(outside.Vertexes), residual_solids=len(outside.Solids))
        if not (outside.Faces or outside.Edges or outside.Vertexes or outside.Solids) and v == 0:
            return dict(result, status='INSIDE', diagnostic_kind='verified_containment',
                        reason='No solid or lower-dimensional geometry outside radial limit')
        if outside.Solids and v > 0 and all(s.isValid() and s.Volume > 0 for s in outside.Solids):
            return dict(result, status='OUTSIDE', diagnostic_kind='measured_violation',
                        reason='Positive-volume solid protrudes outside radial limit')
        return dict(result, reason='CAD difference has an unresolved boundary residual')
    except Exception as exc:
        return dict(result, reason='Envelope geometry operation failed',
                    error_type=type(exc).__name__)


def assess(inventory, manifest):
    """Aggregate measured evidence; never fall back to soft diameter bounds.

    Metadata is a coverage requirement, not a containment assertion. This runs
    only on evaluator-generated inventory, never on designer-supplied results.
    """
    base = dict(method=METHOD, diameter_limit_mm=DIAMETER_MM, height_limit_mm=HEIGHT_MM,
                comparison_allowance_mm=COMPARISON_ALLOWANCE_MM,
                axis=dict(origin_mm=[0, 0, 0], direction=[0, 0, 1]),
                supplied_motor=dict(radius_mm=28.0, z_interval_mm=list(MOTOR_Z_MM)),
                evidence_files=['cad/inventory.json', 'cad/envelope_result.json'])
    def error(reason, **extra):
        return dict(base, status='FAIL', finding_code='missing_evidence',
                    diagnostic_kind='evaluator_error', reason=reason, **extra)
    try:
        rows = inventory['parts']
        expected = [r['instance_id'] for r in manifest['instances']]
        actual = [r['instance_id'] for r in rows]
        if not actual or len(actual) != len(set(actual)) or len(expected) != len(set(expected)):
            return error('Empty or duplicate occurrence inventory')
        if set(expected) != set(actual):
            return error('Envelope occurrence coverage does not match submission',
                         missing_occurrences=sorted(set(expected)-set(actual)),
                         unexpected_occurrences=sorted(set(actual)-set(expected)))
        checks = []
        for row in rows:
            c = row.get('envelope_limit')
            if not isinstance(c, dict) or c.get('method') != METHOD or c.get('radius_limit_mm') != RADIUS_LIMIT_MM:
                return error('Fresh direct envelope evidence required', occurrence=row['instance_id'])
            if c.get('status') not in ('INSIDE', 'OUTSIDE', 'ERROR'):
                return error('Invalid envelope evidence status', occurrence=row['instance_id'])
            checks.append(dict(c, instance_id=row['instance_id']))
        checks.sort(key=lambda c: c['instance_id'])
        errors = [c for c in checks if c['status'] == 'ERROR']
        radial = [c['instance_id'] for c in checks if c['status'] == 'OUTSIDE']
        measured = [c for c in checks if 'bbox_mm' in c]
        bounds = [c['bbox_mm'] for c in measured]
        if any(len(b) != 2 or any(len(row) != 3 for row in b) or
               not all(isinstance(v, (float, int)) and not isinstance(v, bool) and math.isfinite(v)
                       for row in b for v in row) or any(b[0][i] >= b[1][i] for i in range(3)) for b in bounds):
            return error('Invalid measured axial extent')
        # A successful radial certificate without bounds cannot establish height.
        if any('bbox_mm' not in c for c in checks if c['status'] != 'ERROR'):
            return error('Measured axial extent missing')
        zmin = min([MOTOR_Z_MM[0]] + [b[0][2] for b in bounds])
        zmax = max([MOTOR_Z_MM[1]] + [b[1][2] for b in bounds])
        height = zmax-zmin
        axial_failure = height > HEIGHT_MM + COMPARISON_ALLOWANCE_MM
        # Even incomplete coverage may prove failure from a known protrusion.
        failed = bool(radial) or axial_failure
        complete = not errors and len(measured) == len(rows)
        base.update(checked_occurrences=sorted(actual), complete_geometry_coverage=complete,
                    radial_violations=radial, geometry_errors=errors,
                    measured_z_interval_mm=[zmin, zmax], measured_height_mm=height,
                    axial_violation=axial_failure,
                    lower_axial_occurrences=[c['instance_id'] for c in measured if c['bbox_mm'][0][2] == zmin],
                    upper_axial_occurrences=[c['instance_id'] for c in measured if c['bbox_mm'][1][2] == zmax])
        if failed:
            return dict(base, status='FAIL', finding_code='demonstrated_failure',
                        diagnostic_kind='measured_violation',
                        reason='Measured geometry exceeds the radial limit or total axial span')
        if not complete:
            return error('Envelope check incomplete because a geometry operation failed')
        return dict(base, status='PASS', finding_code='verified_pass',
                    diagnostic_kind='verified_containment',
                    reason='Every assembled occurrence fits the radial limit; total axial span including motor fits')
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        return error('Invalid envelope evidence or occurrence inventory', error_type=type(exc).__name__)


def main():
    """Standalone envelope-only replay; never starts services or model calls."""
    import argparse
    from pathlib import Path
    from common import read, write, sha
    from cad import objects
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path, help='New JSON output path; existing evidence is never overwritten')
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError('Use a new output path to preserve previous evidence')
    source = args.source.resolve()
    inputs = {name: sha(source/name) for name in ('assembly.step', 'design_manifest.json')}
    try:
        shapes = objects(source/'assembly.step')
        inventory = dict(source_sha256=inputs['assembly.step'], parts=[
            dict(instance_id=who, envelope_limit=check_shape(shape))
            for who, shape in sorted(shapes.items())])
        result = assess(inventory, read(source/'design_manifest.json'))
    except Exception as exc:
        inventory = None
        result = dict(status='FAIL', finding_code='missing_evidence',
                      diagnostic_kind='evaluator_error', method=METHOD,
                      reason='Could not import complete assembly geometry for envelope check',
                      error_type=type(exc).__name__)
    if any(sha(source/name) != value for name, value in inputs.items()):
        raise RuntimeError('Input changed during envelope check')
    write(args.output, dict(pipeline_version='hybrid-v1.3.27', criterion='HC-03',
                            scope='Envelope only; not a full evaluation or revised total score',
                            input_hashes=inputs, result=result, inventory=inventory))


if __name__ == '__main__':
    main()
