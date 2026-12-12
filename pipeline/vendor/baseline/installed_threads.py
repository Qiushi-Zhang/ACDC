"""Source-backed, measured nominal installed-thread attachment adapter.

Prospective idealization: a correctly matched, engaged, installed thread is
secured against loosening. This supplies kinematic ownership, not load capacity,
thread formation, tightening, preload or an assembly certificate.
"""
from common import read,write,finding
from fastener_seating import source_values,audit as screw_seating,receiver_references

def inserts(man,procurement,fits):
    meta={p['instance_id']:p for p in man['instances']};results=[]
    for identity,m in sorted(meta.items()):
        if 'INSERT' not in m.get('roles',[]):continue
        source=source_values(procurement,identity,['diameter','thread_pitch','length'])
        if m.get('material') not in ['steel','brass','aluminum'] or m.get('nominal_thread') not in ['M2','M3']:
            source=None
        if source is not None and abs(source['diameter']-float(m['nominal_thread'][1:]))>1e-7:source=None
        candidates=[(item,t) for item in procurement.get('items',[]) if item.get('status')=='PASS' and [identity] in item.get('unit_groups',[])
                    for t in item.get('tests',[]) if t.get('insert')==identity and t.get('dimension')=='prepared_hole' and t.get('status')=='PASS']
        record=dict(a=identity,b=None,id='installed_insert:'+identity)
        if source is None or len(candidates)!=1:
            results.append(dict(record,**finding(False,'Exact insert diameter/pitch/installed-length and finished STI receiver correspondence required')));continue
        evidence=candidates[0][1];refs=evidence.get('receiver_measurement',{}).get('candidates',[])
        rows=[r for r in fits if any(r['interface_id']==ref['interface_id'] for ref in refs)
              and r.get('submitted',{}).get('shaft_occurrence')==identity and not r.get('error')]
        if len(rows)!=1 or rows[0].get('seat_land_mm',0)<source['diameter']-1e-7:
            results.append(dict(record,**finding(False,'Unique measured external insert engagement of at least 1D required')));continue
        row=rows[0];record['b']=row['submitted']['hole_occurrence']
        if meta.get(record['b'],{}).get('material')!='PLA':
            results.append(dict(record,**finding(False,'Nominal STI adapter currently covers the specified printed receiver')));continue
        results.append(dict(record,**finding(True,'Measured >=1D installed insert engagement and exact source-backed finished STI representation'),
                            locked_dofs=['tx','ty','tz','rx','ry','rz'],
                            witnesses=[dict(interface_id=row['interface_id'],engagement_mm=row['seat_land_mm'],minimum_mm=source['diameter'],
                                            hole_face=row['hole_face']['face'],insert_face=row['shaft_face']['face'])],
                            assumption='Nominal installed matching helical insert secured; no finite retention-capacity claim'))
    return results

def execute(source,run):
    import FreeCAD
    import Part
    source,run=__import__('pathlib').Path(source),__import__('pathlib').Path(run)
    man=read(source/'design_manifest.json');meta={p['instance_id']:p for p in man['instances']}
    procurement=read(run/'procurement_result.json');connections=read(source/'structural_interfaces.json')['connections']
    rows=inserts(man,procurement,read(run/'cad/fits.json'));parts={}
    def checkpoint():
        write(run/'installed_thread_attachments.json',dict(method='measured-source-backed-installed-thread-v1',connections=rows,
              scope='Nominal kinematic attachment only; installation and strength remain independently scored'))
    checkpoint()
    for identity in meta:
        s=Part.Shape();s.read(str(run/'cad/parts'/(identity+'.brep')));parts[identity]=s
    for identity,m in sorted(meta.items()):
        if 'FASTENER' not in m.get('roles',[]):continue
        refs=receiver_references(identity,{},connections,meta)
        if len(refs)!=1:continue
        # Axis is measured from the actual shank cylinder; no submitted torque
        # or success flag is used. Source/geometry checks occur in screw_seating.
        axes=[f.Surface.Axis for f in parts[identity].Faces if type(f.Surface).__name__=='Cylinder' and f.Orientation=='Forward']
        if not axes:continue
        result=screw_seating(parts,identity,refs[0],list(axes[0]),meta,procurement)
        if result['status']!='PASS':
            reverse=screw_seating(parts,identity,refs[0],[-v for v in axes[0]],meta,procurement)
            if reverse['status']=='PASS':result=reverse
        rows.append(dict(result,id='installed_screw:'+identity,a=identity,b=refs[0],
                         locked_dofs=['tx','ty','tz','rx','ry','rz'] if result['status']=='PASS' else [],
                         witnesses=[dict(screw_face=result.get('screw_face'),insert_face=result.get('insert_face'),head_seats=result.get('head_seats',[]))] if result['status']=='PASS' else [],
                         assumption='Nominal matched thread installed and secured; no tightening or finite capacity certificate'))
        checkpoint()
    output=dict(method='measured-source-backed-installed-thread-v1',connections=rows,
                scope='Nominal kinematic attachment only; installation and strength remain independently scored')
    write(run/'installed_thread_attachments.json',output);return output

def bounded_execute(source,run):
    from common import command,ROOT
    from subprocess import TimeoutExpired
    try:return command([ROOT/'installed_threads.py',source,run],run/'installed_threads.log',300,cad=True)
    except TimeoutExpired:
        path=run/'installed_thread_attachments.json'
        partial=read(path) if path.exists() else dict(connections=[])
        partial.update(coverage_complete=False,coverage_limit_seconds=300,
                       missing_evidence=[dict(reason='Nominal installed-thread geometry exceeded 300 s; unvisited attachments remain unverified')])
        write(path,partial);return partial

if __name__=='__main__':
    import sys
    execute(*sys.argv[1:])
