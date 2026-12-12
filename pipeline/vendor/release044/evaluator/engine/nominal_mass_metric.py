"""User-authorized CAD aluminum proxy, independent of supplier mass evidence.

This is a benchmark mass model, not a reconstruction of actual purchased parts.
Only the mass/inertia metric consumes it; FEM and source checks are unchanged.
"""
import math

DENSITY_G_MM3 = 0.0027
MODEL = 'purchased-aluminum-cad-proxy-v1'
LIMITATIONS = [
    'Purchased hardware is assigned the benchmark density 0.0027 g/mm3 regardless of its real material.',
    'Bearing rings use only represented CAD material; omitted balls, cages, seals and other internals are not reconstructed.',
    'A logical insert uses the existing solid thread-envelope cylinder of nominal thread diameter and installed insert length; this is not its actual helical material volume.',
    'The fixed supplied motor remains 131 g once and its internals remain excluded from output-referred inertia.',
    'This convention does not certify sourcing, actual mass, actual inertia, restraint, motion or strength.',
]


def positive(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError('Invalid positive nominal mass quantity: ' + label)
    return float(value)


def logical_insert(record):
    thread = record['thread']
    if not isinstance(thread, str) or not thread.startswith('M'):
        raise ValueError('Logical insert requires a metric nominal thread')
    diameter = positive(float(thread[1:]), 'insert diameter')
    length = positive(record['insert_length_mm'], 'insert length')
    radius = diameter / 2
    volume = math.pi * radius * radius * length
    mass = volume * DENSITY_G_MM3
    return dict(mass_g=mass, volume_mm3=volume, radius_mm=radius, length_mm=length,
                axial_inertia_g_mm2=mass * radius * radius / 2,
                transverse_inertia_g_mm2=mass * (3 * radius * radius + length * length) / 12,
                method='nominal_thread_envelope_cylinder_times_aluminum_density')


def evaluate(ctx):
    from common import DENSITIES
    from purchase_inventory import classify
    docs, jobs = ctx['documents'], ctx['job_results']
    inventory = jobs.get('inventory', {})
    if inventory.get('status') != 'DECIDED':
        return dict(status='UNRESOLVED', model=MODEL, reason='Measured inventory unavailable', mass_g=None, points=None)
    records = docs['design_manifest.json']['instances']
    meta = {p['instance_id']: p for p in records}
    part_records = inventory['evidence']['parts']
    parts = {p['instance_id']: p for p in part_records}
    if len(meta) != len(records) or len(parts) != len(part_records) or set(meta) != set(parts):
        raise ValueError('Nominal mass inventory coverage mismatch')
    external = {s['id'] for g in docs.get('external_mounting.json', {}).get('groups', [])
                for s in g['interfaces']['installed_screws']}
    purchase = classify(docs, external)
    if purchase['problems'] or purchase['unresolved_native']:
        return dict(status='UNRESOLVED', model=MODEL, reason='Mass unit ownership unavailable',
                    problems=purchase['problems'], unresolved_native=purchase['unresolved_native'], mass_g=None, points=None)
    purchased = {n: u for u in purchase['units'] for n in u['members'] if n in meta}
    rows, missing = [], []
    known = 131.
    for n, p in meta.items():
        if 'SUPPLIED' in p['roles']:
            continue
        volume = positive(parts[n]['volume_mm3'], n + ' volume')
        rho = DENSITY_G_MM3 if n in purchased else DENSITIES[p['material']]
        rho = positive(rho, n + ' density')
        mass = volume * rho
        row = dict(instance=n, mass_g=mass, volume_mm3=volume, density_g_mm3=rho,
                   method='measured_CAD_volume_times_assumed_aluminum_density' if n in purchased else 'measured_CAD_volume_times_published_density',
                   approximate_purchased_mass=n in purchased)
        if n in purchased:
            row['purchase_unit'] = purchased[n]['id']
        if 'inertia_com_mm5' in parts[n]:
            tensor = parts[n]['inertia_com_mm5']
            if len(tensor) != 3 or any(len(r) != 3 for r in tensor) or any(not math.isfinite(v) for r in tensor for v in r):
                raise ValueError('Invalid measured inertia tensor')
            row['inertia_tensor_com_g_mm2'] = [[v * rho for v in r] for r in tensor]
            row['polar_inertia_com_g_mm2'] = tensor[2][2] * rho
        rows.append(row)
        known += mass
    inserts = {r['id']: r for r in docs['structural_interfaces.json'].get('nominal_inserts', [])}
    for u in purchase['units']:
        # Unit kind is an open vocabulary; actual nominal receiver membership
        # identifies logical inserts independently of that descriptive label.
        if not any(member in inserts for member in u['members']):
            continue
        if len(u['members']) != 1 or u['members'][0] not in inserts or u['members'][0] in meta:
            raise ValueError('Logical insert must bind exactly one unrepresented nominal insert')
        identity = u['members'][0]
        proxy = logical_insert(inserts[identity])
        rows.append(dict(proxy, logical_insert=identity, purchase_unit=u['id'], members=u['members'],
                         density_g_mm3=DENSITY_G_MM3, approximate_purchased_mass=True))
        known += proxy['mass_g']
    return dict(status='DECIDED', model=MODEL, mass_g=known, known_subtotal_g=known,
                points=4 * max(0., min(1., (281 - known) / 150)), missing=missing, contributions=rows,
                motor_mass_g=131., mass_is_nominal_estimate=True, supplier_mass_evidence_required=False,
                independent_of_operating_motion=True, reason='Complete user-authorized nominal mass model',
                limitations=LIMITATIONS)
