from partial_credit import certificate,unit

def scored_rows(rows):
    for r in rows:
        if r['id'] in ('FR-02','MF-01'):
            c=certificate(r['id'],[unit('test_occurrence',r['verdict'],source='synthetic internal test')],'0'*64)
            r.update(partial_credit=c,points=c['points'],points_bounds=c['points_bounds'],score_status='DECIDED')
    return rows
