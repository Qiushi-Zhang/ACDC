"""Necessary consistency checks for solid Boolean measurements.

These checks detect unreliable kernel output; they do not prove arbitrary BRep
correctness or replace an equivalence solver. No healing/fuzzy tolerance/fallback.
Inputs are detached before operations and their exact serialization is preserved.
"""
import math
from outcomes import IntegrityFailure

class BooleanMeasurementError(ArithmeticError):
    pass

def volume(shape, label):
    if not shape.isNull() and not shape.isValid():
        raise BooleanMeasurementError(label + ': invalid Boolean topology')
    value=float(shape.Volume)
    if not math.isfinite(value) or value < 0:
        raise BooleanMeasurementError(label + ': nonfinite or negative volume')
    if shape.isNull() and value != 0:
        raise BooleanMeasurementError(label + ': nonzero null-shape volume')
    return value

def detached(shape):
    from cad_copy import clone
    return clone(shape)

def _operation(a,b,method,label):
    before=(a.exportBrepToString(),b.exportBrepToString())
    try:
        result=getattr(detached(a),method)(detached(b))
        value=volume(result,label)
    finally:
        if before!=(a.exportBrepToString(),b.exportBrepToString()):
            raise IntegrityFailure('INTEGRITY_HALT: '+label + ': Boolean/copy mutated source BRep')
    return value

def differences(a,b,tolerance,*,label='material correspondence'):
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError('Positive finite comparison tolerance required')
    va,vb=volume(a,label+' input A'),volume(b,label+' input B')
    if va<=0 or vb<=0:
        raise BooleanMeasurementError(label + ': positive-volume solid inputs required')
    da=_operation(a,b,'cut',label+' A minus B')
    db=_operation(b,a,'cut',label+' B minus A')
    common=_operation(a,b,'common',label+' intersection')
    if da>va+tolerance or db>vb+tolerance or common>min(va,vb)+tolerance:
        raise BooleanMeasurementError(label + ': Boolean volume exceeds operand')
    if abs(va-da-common)>tolerance or abs(vb-db-common)>tolerance:
        raise BooleanMeasurementError(label + ': Boolean volume partition inconsistent')
    # D3 showed a mutually consistent wrong partition (full differences, empty
    # intersection). Independent-copy identities are necessary negative controls.
    for name,s,v in [('A',a,va),('B',b,vb)]:
        copy=detached(s)
        d1=_operation(s,copy,'cut',label+' '+name+' minus own copy')
        d2=_operation(copy,s,'cut',label+' '+name+' copy minus original')
        same=_operation(s,copy,'common',label+' '+name+' own-copy intersection')
        if d1>tolerance or d2>tolerance or abs(same-v)>tolerance:
            raise BooleanMeasurementError(label + ': independent-copy identity failed; correspondence unresolved, not designer mismatch')
    return dict(a_minus_b_mm3=da,b_minus_a_mm3=db,common_mm3=common,
                symmetric_difference_mm3=da+db,consistency_checks='volume-partition-and-independent-copy-identities-v1',
                tolerance_mm3=tolerance,proof_scope='Necessary kernel sanity checks; not universal Boolean correctness')
