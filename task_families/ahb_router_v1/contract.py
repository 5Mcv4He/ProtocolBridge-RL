"""Typed finite topology and byte-enumerated external semantics."""
import re


def validate(c):
    if not isinstance(c,dict) or set(c)!={'task_id','windows','transfer_bytes','delivery'}:raise ValueError('Exact routed-conversion contract required')
    if not isinstance(c['task_id'],str) or not re.fullmatch(r'a2pr_[a-z][a-z0-9_]{0,40}_v1',c['task_id']):raise ValueError('Invalid identity')
    if not isinstance(c['windows'],list) or not 2<=len(c['windows'])<=3:raise ValueError('Two or three independently observed targets')
    for w in c['windows']:
        if not isinstance(w,list) or len(w)!=2 or any(type(x)!=int for x in w):raise ValueError('Exact base/size pairs')
        b,n=w
        if b<0 or b%4 or not 16<=n<=4096 or n%4 or b+n>2**32:raise ValueError('Aligned nonwrapping aperture required')
    for i,(b,n) in enumerate(c['windows']):
        if any(max(b,a)<min(b+n,a+m) for a,m in c['windows'][:i]):raise ValueError('Overlapping targets')
    lo=min(b for b,n in c['windows']);hi=max(b+n for b,n in c['windows'])
    if hi-lo>65536:raise ValueError('Envelope exceeds qualified core domain')
    if c['transfer_bytes'] not in ([4],[1,2,4]) or any(type(x)!=int for x in c['transfer_bytes']):raise ValueError('Unsupported transfer sizes')
    if c['delivery']!='rtl_implementation':raise ValueError('Other delivery forms not qualified')
    return c


def envelope(c):
    validate(c);lo=min(b for b,n in c['windows']);hi=max(b+n for b,n in c['windows'])
    return dict(task_id='a2p_component_v1',base=lo,size=hi-lo,transfer_bytes=c['transfer_bytes'],delivery='rtl_implementation')


def mapped(c,address,n,write):
    validate(c)
    if type(address)!=int or not 0<=address<2**32 or type(n)!=int or n not in (1,2,4) or type(write)!=bool:raise ValueError('Bounded typed request')
    targets=[i for i,(base,size) in enumerate(c['windows']) if all(base<=x<base+size for x in range(address,address+n))]
    if n not in c['transfer_bytes'] or address%n or len(targets)!=1:return dict(target=-1,local_address=0,strobe=0,error=1)
    i=targets[0];local=address-c['windows'][i][0]
    return dict(target=i,local_address=local-local%4,strobe=sum(1<<((address+j)%4) for j in range(n)) if write else 0,error=0)


def obligations(c):
    validate(c);return dict(protocol=['AHB_ADDRESS_DATA_PHASE','TWO_CYCLE_ERROR','APB_SETUP_ACCESS','WAIT_STABILITY'],
        routing=['ONE_HOT_TARGET','LOCAL_WORD_ADDRESS','UNMAPPED_WITHOUT_EXTERNAL_APB','TARGET_MEMORY_IDENTITY','SELECTED_RESPONSE_ONLY'],
        interaction=['TARGET_X_READ_WRITE_X_ERROR','TARGET_X_WAIT_BOUNDARY','TARGET_X_RESET_SETUP_ACCESS_COMMIT','TARGET_SWITCH_WITH_OVERLAPPING_AHB_PHASES'],
        target_count=len(c['windows']),reset_pairs=[[i,stage] for i in range(len(c['windows'])) for stage in (1,2,3)])
