"""Mass is independent of motion and unrelated catalog dimensional verdicts.

Retain the published mass model. Unrepresented bearing/insert material requires
verified per-unit mass; no solid-fill approximation or guessed supplier weight.
"""
import math

def evaluate(ctx):
    from common import DENSITIES
    from purchase_inventory import classify
    docs=ctx['documents'];jobs=ctx['job_results'];inventory=jobs.get('inventory',{})
    if inventory.get('status')!='DECIDED':return dict(status='UNRESOLVED',reason='Measured inventory unavailable',mass_g=None,points=None)
    meta={p['instance_id']:p for p in docs['design_manifest.json']['instances']}
    parts={p['instance_id']:p for p in inventory['evidence']['parts']}
    if set(meta)!=set(parts):raise ValueError('Mass inventory coverage mismatch')
    external={s['id'] for g in docs.get('external_mounting.json',{}).get('groups',[]) for s in g['interfaces']['installed_screws']}
    purchase=classify(docs,external)
    if purchase['problems'] or purchase['unresolved_native']:
        return dict(status='UNRESOLVED',reason='Mass unit ownership unavailable',problems=purchase['problems'],unresolved_native=purchase['unresolved_native'],mass_g=None,points=None)
    e=jobs.get('catalog',{}).get('evidence',{})
    if e.get('category')=='PIPELINE_GAP':e=e.get('evidence',{})
    facts=e.get('units',{})
    represented_by_unit={n:u for u in purchase['units'] if u['kind']=='bearing' for n in u['members']}
    rows=[];missing=[];known=131.
    for n,p in meta.items():
        if 'SUPPLIED' in p['roles'] or n in represented_by_unit:continue
        volume=parts[n]['volume_mm3'];rho=DENSITIES[p['material']]
        if not math.isfinite(volume) or volume<=0:raise ValueError('Invalid measured mass volume')
        mass=volume*rho;known+=mass
        rows.append(dict(instance=n,mass_g=mass,method='measured_CAD_volume_times_published_density'))
    for u in purchase['units']:
        if u['kind'] not in ('bearing','insert'):continue
        f=facts.get(u['id'],{});mass=f.get('dimensions',{}).get('unit_mass_g')
        if f.get('unit')!=u or isinstance(mass,bool) or not isinstance(mass,(int,float)) or not math.isfinite(mass) or mass<=0:
            missing.append(dict(unit=u['id'],kind=u['kind'],reason='Verified complete purchased-unit mass unavailable'));continue
        known+=mass;rows.append(dict(purchase_unit=u['id'],members=u['members'],mass_g=mass,method='verified_supplier_unit_mass'))
    result=dict(status='UNRESOLVED' if missing else 'DECIDED',mass_g=None if missing else known,
                points=None if missing else 4*max(0.,min(1.,(281-known)/150)),
                known_subtotal_g=known,missing=missing,contributions=rows,motor_mass_g=131.,
                reason='Missing complete unit mass' if missing else 'Complete published mass model',
                model='CAD material for ordinary product parts, fixed supplied motor once, verified complete bearing and logical-insert unit masses; external fixture screws excluded',
                independent_of_operating_motion=True)
    return result
