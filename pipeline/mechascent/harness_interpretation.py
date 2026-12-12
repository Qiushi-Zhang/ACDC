"""Explicit, evidence-bound vocabulary interpretation; never physical repair.

Original bytes are retained. Only logical implications of the already-declared
supplied-unit model are supported here. New physics is not an alias.
"""
import copy
import shutil
from pathlib import Path
from .config import read
from .files import tree, write, digest

POLICY = 'published-vocabulary-interpretation-v1'


def normalize(documents, proposals):
    docs = copy.deepcopy(documents); records = []; seen = set()
    for proposal in proposals:
        file, pointer, rule = (proposal[k] for k in ('file', 'pointer', 'rule'))
        if (file, pointer) in seen: raise ValueError('Repeated interpretation target')
        seen.add((file, pointer))
        parts = pointer.split('/')[1:]
        man = docs['design_manifest.json']; ids = set(man.get('motor', {}).get('instances', []))
        model = man.get('motor', {}).get('model')
        if model not in (None, 'MAD5008EEE240KV'): raise ValueError('Cannot reinterpret a different motor model')
        if len(ids) != 2: raise ValueError('Exactly two original supplied motor occurrences required')
        if rule == 'motor-role-implies-generic-motor':
            if file != 'design_manifest.json' or len(parts) != 3 or parts[0] != 'instances' or parts[2] != 'roles' or not parts[1].isdigit():
                raise ValueError('Motor role implication requires an exact original roles pointer')
            row = man['instances'][int(parts[1])]; old = row['roles']
            if (row['instance_id'] not in ids or 'SUPPLIED' not in old
                    or len(set(old)&{'MOTOR_STATOR', 'MOTOR_ROTOR'}) != 1 or 'MOTOR' in old):
                raise ValueError('Original supplied rotor/stator evidence absent, contradictory, or already canonical')
            row['roles'] = old + ['MOTOR']; new = row['roles']
        elif rule == 'published-motor-connection-alias':
            if file != 'structural_interfaces.json' or len(parts) != 3 or parts[0] != 'connections' or parts[2] != 'mechanism' or not parts[1].isdigit():
                raise ValueError('Motor alias requires an exact original connection pointer')
            row = docs[file]['connections'][int(parts[1])]; old = row['mechanism']
            if old != 'supplied_motor_internal_revolute' or {row['a'], row['b']} != ids or row['free_dofs'] != ['rz']:
                raise ValueError('Alias does not identify the exact original supplied revolute pair')
            units = [u for u in docs['assembly_plan.json']['assembly_units'] if u['kind'] == 'purchased' and set(u['members']) == ids]
            queries = [q for q in docs['rotational_support.json']['rotating'] if {q['instance'], q['reference']} == ids]
            if len(units) != 1 or len(queries) != 1:
                raise ValueError('Alias needs one original purchased unit and rotor/stator motion query')
            row['mechanism'] = 'supplied_motor'; new = row['mechanism']
        else:
            raise ValueError('Unpublished interpretation rule')
        records.append(dict(proposal=proposal, original=old, interpreted=new,
                            authority='SUPPLIED_UNIT_MODELS.txt and FULL_NON_FEM_CORRECTION_2.txt'))
    return docs, records


def create_view(source, target, proposals):
    source, target = Path(source), Path(target)
    before = tree(source)
    docs = {name: read(source/name) for name in before if name.endswith('.json')} if proposals else {}
    interpreted, records = normalize(docs, proposals) if proposals else ({}, [])
    if target.exists(): raise ValueError('Interpretation view already exists')
    shutil.copytree(source, target)
    # Saved submissions are immutable (directories may be 0555). Only the new
    # derived view is writable during its construction; never chmod the source.
    target.chmod(0o700)
    for directory in target.rglob('*'):
        if directory.is_dir(): directory.chmod(0o700)
    changed = {r['proposal']['file'] for r in records}
    for name in changed: write(target/name, interpreted[name])
    after = tree(target)
    if tree(source) != before or any(after[n] != h for n,h in before.items() if n not in changed):
        raise ValueError('Interpretation changed original files or nonsemantic artifacts')
    for p in target.rglob('*'):
        if p.is_file(): p.chmod(0o444)
        elif p.is_dir(): p.chmod(0o555)
    target.chmod(0o555)
    receipt = dict(policy=POLICY, original_hashes=before, interpreted_hashes=after, records=records,
                   changed_files=sorted(changed), geometry_changed=False, physical_model_changed=False,
                   qualification='Vocabulary interpretation only; all engineering admission and measured predicates still run')
    receipt['sha256'] = digest(receipt)
    return receipt


def deterministic_proposals(source):
    """Apply only already-published logically necessary vocabulary implications.

    Invalid JSON or an unproven implication is left to original admission; no
    guess, geometric repair or provider call is used.
    """
    try:
        names = ('design_manifest.json', 'structural_interfaces.json', 'assembly_plan.json', 'rotational_support.json')
        docs = {name: read(Path(source)/name) for name in names}
        candidates = []
        for i, row in enumerate(docs['design_manifest.json'].get('instances', [])):
            if 'MOTOR' not in row.get('roles', []) and set(row.get('roles', [])) & {'MOTOR_STATOR', 'MOTOR_ROTOR'}:
                candidates.append(dict(file='design_manifest.json', pointer='/instances/'+str(i)+'/roles',
                    rule='motor-role-implies-generic-motor', reason='Already published supplied-unit implication'))
        for i, row in enumerate(docs['structural_interfaces.json'].get('connections', [])):
            if row.get('mechanism') == 'supplied_motor_internal_revolute':
                candidates.append(dict(file='structural_interfaces.json', pointer='/connections/'+str(i)+'/mechanism',
                    rule='published-motor-connection-alias', reason='Already published exact supplied motor alias'))
        valid = []
        for proposal in candidates:
            try: normalize(docs, [proposal])
            except (ValueError, KeyError, TypeError, IndexError): continue
            valid.append(proposal)
        return valid
    except (ValueError, KeyError, TypeError, OSError):
        return []
