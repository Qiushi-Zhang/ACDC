"""Deliver the complete published packet before enabling designer work tools."""
import hashlib

WARNING = (
    'MANDATORY170: Read OPERATING_JOINTS170.txt and operating_kinematics.schema.json. Submit operating_kinematics.json with complete exact-ID body tree, frames, joint axes, realization references and loop/gear coverage. Do not infer or omit relationships. STRICT TYPED CONTRACT129: IDs are opaque. Use only exact registry types, laws and processes; never invent aliases. All connections, assembly paths and final state must be fully declared. Mechanical evaluation is programmatic and cannot infer missing intent. Only sourcing uses an evaluator agent. '
    'MANDATORY PREPARATION: Read the complete submission packet below before designing. '
    'A final submission rejected for missing files, invalid fields, or inconsistent '
    'CAD/part/face/connection references receives 0/100 experiment points, with the '
    'exact reasons reported. Valid JSON alone is insufficient. '
    'Use submit(final=false) to check and correct a provisional submission. '
    'Final hand-in ends the stage once; it does not guarantee admission. '
    'Evaluator implementation/integrity errors are not design-format zeros. '
    'Call acknowledge_submission_requirements after reviewing the packet to unlock '
    'design tools. An acknowledgement is not engineering acceptance or proof of comprehension.'
)

TOOL = {
    'name': 'acknowledge_submission_requirements',
    'description': 'Confirm review of the complete initial submission packet before design tools are enabled.',
    'parameters': {
        'type': 'object', 'additionalProperties': False,
        'properties': {
            'reviewed_complete_packet': {'type': 'boolean'},
            'understands_rejected_final_scores_zero': {'type': 'boolean'},
            'understands_cross_file_and_cad_bindings': {'type': 'boolean'},
        },
        'required': ['reviewed_complete_packet', 'understands_rejected_final_scores_zero',
                     'understands_cross_file_and_cad_bindings'],
    },
}


def packet_prompt(packet, inputs):
    """No preview/truncation: every published file is included with its digest.

    Read the actual stage copies, not a separate developer interpretation. The
    packet inventory excludes previous designs and runtime-generated inputs.
    """
    sections = [WARNING]
    hashes = {}
    for source in sorted(packet.rglob('*')):
        if not source.is_file():
            continue
        name = source.relative_to(packet).as_posix()
        content = (inputs / name).read_bytes()
        if content != source.read_bytes():
            raise RuntimeError('Submission packet differs from frozen package: ' + name)
        hashes[name] = hashlib.sha256(content).hexdigest()
        sections.append(f'BEGIN /inputs/{name} SHA256 {hashes[name]}\n'
                        + content.decode('utf-8') + f'\nEND /inputs/{name}')
    return '\n\n'.join(sections), hashes


def preparation_result(call_name, arguments, state):
    """Return None only when normal routing is allowed. Final receipt stays final."""
    if call_name == TOOL['name']:
        fields = set(TOOL['parameters']['required'])
        if not isinstance(arguments, dict) or set(arguments) != fields or any(arguments[k] is not True for k in fields):
            return {'accepted': False, 'error': 'Confirm all three preparation statements explicitly as true.'}
        state['submission_requirements_acknowledged'] = True
        return {'accepted': True, 'design_tools_enabled': True,
                'engineering_acceptance': False, 'rejected_final_score': 0}
    if state.get('submission_requirements_acknowledged'):
        return None
    # Preserve053: explicit/ordinary final answers always end the stage once.
    # The model may abandon preparation and hand in its current files; admission
    # and the existing zero policy then apply, rather than another coaching loop.
    if call_name == 'submit' and bool(arguments.get('final', True)):
        return None
    return {'accepted': False, 'error': 'PREPARATION_REQUIRED',
            'instruction': WARNING, 'tool_executed': False}
