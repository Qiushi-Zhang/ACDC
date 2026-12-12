from .common import now

def is_transport_failure(error):
    return getattr(error,'status',None)==0 and any(s in str(error).lower() for s in ('response ended prematurely','connection reset','connection broken','read timed out','api worker ended without a complete response'))


def reserve_unknown(st,usage,count,maximum,reason):
    amount=int(count)+int(maximum)
    if min(count,maximum)<0:raise ValueError('Invalid interrupted request reservation')
    record={'time':now(),'reason':reason[:160],'next_completed_response':st['calls']+1,'input_token_reservation':int(count),'output_token_ceiling':int(maximum),'reserved_tokens':amount,'actual_usage':None,'actual_usd':None,'note':'Conservative budget reservation only; not measured usage or invoice.'}
    st.setdefault('transport_unknown_usage',[]).append(record);usage.unknown_reserve+=amount
    st['unknown_transport_token_reserve']=usage.unknown_reserve;st['uncertain_inflight_usage']=True
    return record
