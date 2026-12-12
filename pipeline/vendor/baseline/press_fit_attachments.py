"""Nominal anti-creep certificates from measured and installation-screened fits.

The frozen pilot permits interference fits after its geometric/installation
screen. A positive result supplies radial/tilt and anti-creep attachment evidence
under that idealization. It does NOT supply bilateral axial stops, finite friction
capacity, joint strength or a complete rigid-group certificate.
"""
import math
import numpy as np
from cylindrical_seats import full_cylinder,pair_frame


def certify(record):
    measured=record.get('measured',{});submitted=measured.get('submitted',{})
    result={'interface_id':record.get('interface_id'),'a':submitted.get('hole_occurrence'),
            'b':submitted.get('shaft_occurrence'),'status':'NOT_ESTABLISHED',
            'finding_code':'missing_evidence','locked_local_dofs':[],
            'axial_retention_certified':False,
            'scope':'Nominal screened interference-fit attachment; no finite friction/strength claim or inferred axial stop'}
    def missing(reason):result['reason']=reason;return result
    if record.get('status')!='PASS':return missing('Fit installation screen did not pass')
    hole=measured.get('hole_face',{});shaft=measured.get('shaft_face',{})
    if not result['a'] or not result['b'] or result['a']==result['b']:
        return missing('Distinct measured mating occurrences required')
    if hole.get('orientation')!='Reversed' or shaft.get('orientation')!='Forward':
        return missing('Receiving bore and exterior male surface are not established')
    frame=pair_frame(hole,shaft)
    measured_frame=measured.get('seat_frame',{})
    cert=measured_frame.get('engagement_certificate',{})
    trimmed_verified=(cert.get('method')=='actual-trimmed-cylinder-common-interval-area'
                      and cert.get('full_circumference') is True and cert.get('face_ids')==[hole.get('face'),shaft.get('face')])
    if (not full_cylinder(hole) or not full_cylinder(shaft)) and not trimmed_verified:
        return missing('Full circumferential cylindrical land requires another measurement adapter')
    if frame is None and trimmed_verified:frame=measured_frame
    if frame is None:return missing('Mating cylinder axes or actual axial overlap are not established')
    lo,hi=frame['axial_interval_mm']
    clearance=2*(hole['Radius']-shaft['Radius'])
    if hi-lo<=1e-5 or clearance>=-1e-5:
        return missing('No positive-length nominal interference; clearance contact cannot establish anti-creep')
    if abs(measured.get('diametral_clearance_mm',math.inf)-clearance)>1e-7:
        return missing('Measured fit dimensions are inconsistent')
    return dict(result,status='PASS',finding_code='verified_pass',
                reason='Actual full-cylinder interference and prescribed installation screen establish nominal anti-creep attachment',
                locked_local_dofs=['tx','ty','rx','ry','rz'],
                contact_interval_mm=[lo,hi],diametral_clearance_mm=clearance,
                nominal_contact_area_mm2=2*math.pi*hole['Radius']*(hi-lo),
                measured_faces=[hole['face'],shaft['face']],axis=frame['axis'],origin_mm=frame['origin_mm'])


def audit(fit_result):
    return {'method':'measured-screened-interference-attachment-v1',
            'interfaces':[certify(r) for r in fit_result.get('interfaces',[])]}
