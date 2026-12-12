"""Closed public schema for explicit operating relationships."""
from copy import deepcopy
from schemas import obj, arr, ID, IDS, HASH, VEC, NUMBER
from joint_contract170 import MODEL, KINDS

def closed(fields):
    return dict(obj(fields), additionalProperties=False)

def schema():
    transform = closed(dict(origin_mm=VEC, x_axis=VEC, z_axis=VEC))
    joint = closed(dict(id=ID, parent=ID, child=ID, type={'enum':list(KINDS)},
        origin_parent=transform, child_frame_at_zero=transform,
        axis={'anyOf':[VEC, {'type':'null'}]}, reference_position=NUMBER,
        limits={'anyOf':[closed(dict(lower=NUMBER, upper=NUMBER)), {'type':'null'}]},
        connections=dict(IDS, minItems=1)))
    return deepcopy(closed(dict(model={'const':MODEL}, assembly_step_sha256=HASH,
        units={'const':'mm_rad'}, root_body=ID, input_body=ID, output_body=ID,
        bodies=dict(arr(closed(dict(body=ID, frame_world=transform))),minItems=1),
        joints=arr(joint), closure_joints=arr(joint), gear_connections=IDS,
        contact_connections=IDS)))
