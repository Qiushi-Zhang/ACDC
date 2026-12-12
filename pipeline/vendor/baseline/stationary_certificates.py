"""Report the distinction between a candidate connection graph and torque transfer.

The current edge adapter measures minimum distance, not seated fastener contacts,
preload, positive form closure or directional reaction capability. The measured planar form-closure adapter supplies an independent sufficient
certificate for supported connections; proximity graph connectivity alone does not. This module
does not accept designer-supplied 'verified' flags as measurement evidence.
"""


def mountability(anchors, reaction_members, reachable, edges, measured_connections=(), rigid=None):
    anchors = sorted(set(anchors))
    members = sorted(set(reaction_members))
    reachable = sorted(set(reachable))
    candidates = [dict(a=e.get('a'), b=e.get('b'), type=e.get('type'),
                       distance_mm=e.get('distance_mm')) for e in edges]
    # Only evaluator-produced CAD measurements enter this separate argument.
    # Flags copied from designer edge records never establish a constraint.
    certified=set(anchors);pending=list(certified);graph={}
    for c in measured_connections:
        if c.get('status')!='FORM_CLOSED':continue
        a,b=c['a'],c['b'];graph.setdefault(a,set()).add(b);graph.setdefault(b,set()).add(a)
    # Reuse only evaluator-produced monotone proofs, never the submitted group membership.
    for proof in (rigid or {}).get('proofs',[]):
        a,b=proof['a'],proof['b']
        graph.setdefault(a,set()).add(b);graph.setdefault(b,set()).add(a)
    while pending:
        for other in graph.get(pending.pop(),set())-certified:certified.add(other);pending.append(other)
    if anchors and members and set(members)<=certified:
        return dict(status='PASS',finding_code='verified_pass',reason='Positive-area fixture anchor and measured form-closure/installed-thread/retained-fit rigid paths cover every stationary reaction member',
                    anchors=anchors,reaction_members=members,certified_reachable=sorted(certified),
                    scope='Nominal geometric directional restraint; no friction, joint load capacity or physical strength claim')
    return dict(
        status='FAIL', finding_code='missing_evidence',
        reason='Fixture-face and candidate stationary graph measured; directional '
               'torque transfer through connections is not certified by proximity '
               'or declared connection type',
        anchors=anchors, reaction_members=members, reachable=reachable,
        nominal_graph_connected=bool(anchors) and bool(members)
                                and set(members) <= set(reachable),
        candidate_connections=candidates,
        certified_reachable=sorted(certified),
        measured_proofs=(rigid or {}).get("proofs",[]),
        unresolved_attachments=(rigid or {}).get("unresolved_attachments",[]),
        missing_certificates=[
            'Geometry-supported torque transfer for every required fixed-member path',
            'Seated fastener/contact or positive form-closure evidence at each connection',
        ],
        limitation='Uncertified connections remain candidate topology only. Motor mounting '
                   'validity remains excluded by the frozen protocol. Missing evidence '
                   'is not a demonstrated physical failure or a strength verdict.')
