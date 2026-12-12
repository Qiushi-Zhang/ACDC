"""Public, versioned semantics. IDs/display names never select mechanical laws.

The registry describes the supported benchmark domain, not arbitrary CAD.
Unknown mechanisms must be added with geometry/solver tests, never guessed.
"""
VERSION = 'mechascent-typed-170-v1'
DOFS = ('tx', 'ty', 'tz', 'rx', 'ry', 'rz')
BODY_CLASSES = ('mechanical_body', 'threaded_fastener', 'washer_spacer',
                'bearing_ring', 'motor_rotor', 'motor_stator')
MANUFACTURING = ('printed', 'purchased', 'supplied')
FEATURES = ('plane', 'cylinder', 'cone', 'gear_teeth', 'thread_receiver',
            'thread_shank', 'drive', 'mounting_region')
PROCESSES = ('translate', 'place', 'fasten', 'insert_install', 'remove',
             'fixture_install', 'fixture_remove', 'press_fit')
BALL_TYPES = ('single_row_deep_groove', 'double_row_angular_contact', 'four_point_contact')
# Free DOFs are a law's declared idealization. Contact/clamp/gear constraints
# are geometry-dependent and are NOT a six-DOF fixed joint by default.
LAWS = {
 'interference_fit': dict(relation='prismatic', free_dofs=['tz'],
     realization='measured_cylindrical_no_creep_seat', geometry='coaxial cylindrical faces; positive engagement; fit check',
     stress='seated_no_creep_sliding_cylinder'),
 'rolling_bearing': dict(relation='revolute', free_dofs=['rz'],
     realization='purchased_two_ring_ball_bearing', geometry='verified plain cylindrical annuli, flat ends, equal axial intervals, protected radial separation and purchased unit',
     stress='ideal_ball_bearing_revolute'),
 'supplied_motor': dict(relation='revolute', free_dofs=['rz'],
     realization='published_supplied_motor', geometry='verified supplied rotor/stator unit and axis',
     stress='supplied_motor_revolute'),
 'bolted': dict(relation='contact', free_dofs=None,
     realization='verified_screw_and_clamp_stack', geometry='thread/head and every adjacent clamp face checked',
     stress='resolved_thread_head_backing_patches'),
 'gear_mesh': dict(relation='gear_relation', free_dofs=None,
     realization='measured_spur_teeth', geometry='measured teeth, centers, module and signed finite flanks',
     stress='finite_flank_pitch_normal'),
 'surface_contact': dict(relation='contact', free_dofs=None,
     realization='measured_frictionless_surface', geometry='actual plane/cylinder/cone contact; positive gap carries no load',
     stress='measured_seated_contact'),
 'thread_engagement': dict(relation='fixed', free_dofs=[],
     realization='nominal_installed_thread', geometry='exact installed screw/receiver pair and engagement',
     stress='nominal_bonded_thread_engagement'),
}

def roles(body):
    result = ['CUSTOM_PRINTED'] if body['manufacturing']=='printed' else ['SUPPLIED'] if body['manufacturing']=='supplied' else []
    result += {'mechanical_body': [], 'washer_spacer': [], 'threaded_fastener':['FASTENER'],
               'bearing_ring':['BEARING'], 'motor_rotor':['MOTOR','MOTOR_ROTOR'],
               'motor_stator':['MOTOR','MOTOR_STATOR']}[body['body_class']]
    return sorted(result)

def bearing_locks(bearing, typed=False):
    if typed:
        if bearing.get('type') not in BALL_TYPES or bearing.get('internal_law')!='ideal_ball_bearing_revolute':
            raise ValueError('Unregistered typed ball-bearing law')
        return list(DOFS[:5])
    from bearing_nominal_network import BEARING_LOCKS
    return BEARING_LOCKS[bearing['type']]

def public():
    return dict(version=VERSION, operating_motion_model='explicit-operating-joints-170-v1', operating_motion_file='operating_kinematics.json', fixed_fastening='Explicit fixed joint plus verified local clamp; nominal operating idealization only, not FEM bond/preload capacity', bearing_geometry_model='plain_cylindrical_annuli', body_classes=list(BODY_CLASSES), manufacturing=list(MANUFACTURING),
                feature_types=list(FEATURES), processes=list(PROCESSES), ball_bearing_types=list(BALL_TYPES),
                laws=LAWS, operational_domain='Two coaxial common-world-Z spur planetary stages; arbitrary positive planet population per stage',
                path_domain='Piecewise linear translations at fixed submitted orientation; explicit tool approach/work/withdrawal',
                fem_domain='Nominal linear seated-contact metric; printed bodies elastic, purchased/supplied bodies rigid load-transfer intermediaries',
                exclusions=['split/slit retainers and circlips/snaprings', 'roller bearings',
                            'undeclared friction/preload', 'unimplemented elastic/rotational assembly trajectories'])
