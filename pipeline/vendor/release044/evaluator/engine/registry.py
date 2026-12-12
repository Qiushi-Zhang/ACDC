"""Executable contract map. The compiler and public method table share this map."""
PROFILE = 'mechascent-v2.0'
VERSION = 'full-fem.explicit-operating-joints170.1'

# Required inputs describe measured predicates, not designer-authored verdicts.
METHODS = {
 'operating_kinematics':dict(handler='operating_kinematics170:evaluate',required=[],criterion='RS-01'),
 'joint_realization':dict(handler='joint_realization170:evaluate',required=[],criterion='RS-01'),
 'all_component_static_strength': dict(handler='fem_adapter:evaluate',required=[],criterion='HC-05'),
 'inventory': dict(handler='benchmark_inventory:evaluate',required=[],criterion='INVENTORY'),
 'transmission': dict(handler='benchmark_transmission:evaluate',required=[],criterion='HC-02'),
 'catalog': dict(handler='benchmark_catalog:evaluate',required=[],criterion='SRC-01'),
 'manufacturing': dict(handler='benchmark_manufacturing:evaluate',required=[],criterion='MF-01'),
 'metrics': dict(handler='benchmark_metrics:evaluate',required=[],criterion='METRICS'),
 'external_mounting': dict(handler='benchmark_mounting:evaluate',required=[],criterion='AS-01'),
 'bearing_support': dict(handler='bearing_support:evaluate', required=['support'], criterion='RS-01'),
 'envelope': dict(handler='adapters:envelope', required=[], criterion='HC-03'),
 'output_inserts': dict(handler='adapters:output_inserts', required=[], criterion='HC-04'),
 'assembly_state': dict(handler='adapters:assembly_state', required=[], criterion='AS-01'),
 'assembly_translation': dict(handler='adapters:assembly_translation', required=[], criterion='AS-01'),
 'assembly_tools': dict(handler='tool_paths:evaluate', required=[], criterion='AS-01'),
 'interference_compatibility': dict(handler='adapters:interference', required=['faces'], criterion='FIT-01'),
 'nominal_receiver': dict(handler='adapters:nominal_receiver', required=['face','insertion_axis','thread','insert_length_mm','installed_offset_mm','through'], criterion='HC-06'),
 'local_clamp': dict(handler='adapters:local_clamp', required=['screw','receiver','target','members','axis','thread_faces','contact_faces'], criterion='RS-01'),
 'installed_thread': dict(handler='adapters:installed_thread', required=['screw_face','receiver_face','insertion_axis','screw_thread','receiver_thread','insert_offset_mm','insert_length_mm','through'], criterion='HC-06'),
 'screw_head': dict(handler='adapters:screw_head', required=['screw','shank_face','head_face','seat_face','thread'], criterion='HC-06'),
 'driver': dict(handler='adapters:driver', required=['drive_id','tool_id','envelope'], criterion='AS-01'),
}

CRITERIA = {
 'FR-02': dict(weight=8.6, depends=['functional_two_stages','RS-01','FR-04'], requirement_group='functional', score_rule='rotating_components_pass_fraction', feasibility_rule='original_full_conjunction'),
 'FR-03': dict(weight=7.65, depends=['output_interface','output_motion']),
 'FR-04': dict(weight=3, depends=['stationary_constraints']),
 'HC-02': dict(weight=5.27, depends=['gear_geometry','two_stage_kinematics']),
 'HC-03': dict(weight=5.27, depends=['envelope']),
 'HC-04': dict(weight=5.27, depends=['output_interface']),
 'HC-05': dict(weight=8.77, depends=['assembly-independent-fem-v1','unevaluable-fem-zero-v1','all_component_static_strength']),
 'HC-06': dict(weight=5.27, depends=['hardware_coverage','nominal_receiver','installed_thread','screw_head']),
 'AS-01': dict(weight=5.0, depends=['assembly_state','part_motion','tool_motion','installation_processes']),
 'MF-01': dict(weight=9.45, depends=['manufacturing'], requirement_group='functional', score_rule='custom_printed_occurrences_pass_fraction', feasibility_rule='all_printed_occurrences'),
 'RS-01': dict(weight=5, depends=['bearing_geometry','verified_attachments','support_network']),
 'FIT-01': dict(weight=3, depends=['nominal_fit_geometry','entry_geometry']),
 'SRC-01': dict(weight=5.95, depends=['purchase_coverage','verified_catalog']),
 'SO-MASS': dict(weight=4.35, depends=['material_mass']),
 'SO-DIAMETER': dict(weight=4.35, depends=['measured_diameter']),
 'SO-HEIGHT': dict(weight=4.35, depends=['measured_height']),
 'SO-INERTIA': dict(weight=9.45, depends=['verified_motion','whole_inventory_inertia']),
}

# Versioned user-approved redistribution. Numerical metric producers retain
# their original physical normalization; benchmark_score maps their points.
SCORING_RULE = 'typed-partial-credit-129-v1'
BASE_WEIGHTS = {'SO-MASS':4., 'SO-DIAMETER':4., 'SO-HEIGHT':4., 'SO-INERTIA':10.}
CRITERIA['SRC-01'].update(score_rule='purchased_units_pass_fraction',feasibility_rule='all_required_units_verified')

BENCHMARK_SCOPES=('benchmark','benchmark_no_torque')
SCOPES=('interfaces','assembly','bearing','pilot')+BENCHMARK_SCOPES

def criteria_for_scope(scope='benchmark'):
 if scope not in BENCHMARK_SCOPES:raise ValueError('A benchmark scoring scope is required')
 from copy import deepcopy
 return {k:deepcopy(v) for k,v in CRITERIA.items() if scope!='benchmark_no_torque' or k!='HC-05'}

def scoring_profile(scope):
 import math
 active=criteria_for_scope(scope)
 return dict(scope=scope,rule=SCORING_RULE,criteria=active,excluded_criteria=['HC-05'] if scope=='benchmark_no_torque' else [],
  maximum_points=math.fsum(v['weight'] for v in active.values()),normalization='none',torque_survival_enabled=scope=='benchmark')

def public():
 return dict(profile=PROFILE,implementation=VERSION,methods=METHODS,criteria=CRITERIA,scoring_profiles={s:scoring_profile(s) for s in BENCHMARK_SCOPES},
  policy='Missing required declarations prevent admission. A failure after admission is an evaluator defect unless a completed nominal predicate proves NO.')
