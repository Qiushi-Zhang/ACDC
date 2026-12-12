"""One body scope used by mesher, assembly, stress and model generation."""
def rigid_bodies(data):
    if data['documents']['design_manifest'].get('submission_version')=='mechascent-typed-170-v1':
        return {n for n,p in data['parts'].items() if 'CUSTOM_PRINTED' not in p['roles']}
    return set(data['validated_motor_pair'])
