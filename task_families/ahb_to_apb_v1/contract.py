"""Finite single-clock conversion domain, not an unconstrained protocol product.

DUT: one32-bit AHB-Lite slave and one32-bit APB4 master. Single transfers,
little-endian byte lanes, exact aligned aperture and two-cycle ERROR response.
The domain is defined before generation; resource qualification is separate.
"""
import re


def validate(c):
    required={'task_id','base','size','transfer_bytes','delivery'}
    if not isinstance(c,dict) or set(c)!=required:
        raise ValueError('Exact finite-conversion fields required')
    if not isinstance(c['task_id'],str) or not re.fullmatch(r'a2p_[a-z][a-z0-9_]{0,40}_v1',c['task_id']):
        raise ValueError('Invalid identity')
    if any(type(c[k])!=int for k in ('base','size')):
        raise ValueError('Integer byte aperture required')
    if not (0<=c['base']<2**32 and 16<=c['size']<=65536 and c['base']%4==0 and c['size']%4==0 and c['base']+c['size']<=2**32):
        raise ValueError('Nonwrapping word-aligned aperture required')
    if c['transfer_bytes'] not in ([4],[1,2,4]):
        raise ValueError('Only word-only and byte/halfword/word contracts supported')
    if any(type(x)!=int for x in c['transfer_bytes']):
        raise ValueError('Exact integer sizes required')
    if c['delivery']!='rtl_implementation':
        raise ValueError('Other artifact forms need a distinct reward contract')
    return c


def map_request(c,address,size,write,data=0):
    """Byte-enumerated semantic anchor; not a DUT or transaction scoreboard.

AHB data is already lane-positioned. APB word address selects the containing
word. Rejected accesses have no APB transaction; data is not silently shifted.
"""
    validate(c)
    if type(address)!=int or not 0<=address<2**32 or type(size)!=int or type(write)!=bool or type(data)!=int or not 0<=data<2**32:
        raise ValueError('Typed request fields required')
    if size not in c['transfer_bytes'] or address%size or not c['base']<=address or address+size>c['base']+c['size']:
        return dict(apb=False,response='ERROR',error_cycles=2)
    lanes=[a%4 for a in range(address,address+size)]
    strobe=sum(1<<lane for lane in lanes) if write else 0
    return dict(apb=True,response='from_pslverr',address=(address-c['base'])//4*4,
                write=write,data=data,strobe=strobe)


def obligations(c):
    validate(c)
    ids=['AHB_ADDRESS_DATA_PHASE','APB_SETUP_ACCESS','WAIT_HOLDS_REQUEST',
         'BACK_TO_BACK_IDENTITY','READ_RESPONSE_IDENTITY','TWO_CYCLE_ERROR',
         'ERROR_RESPONSE_IDENTITY','REJECT_WITHOUT_APB','RESET_CANCEL','COMMITTED_WRITE_RESET','APERTURE_BOUNDARIES']
    if c['transfer_bytes']==[1,2,4]:
        ids+=['BYTE_LANE_MAPPING','PARTIAL_WRITE_PRESERVATION','INACTIVE_LANE_DEFINED']
    else:ids+=['UNSUPPORTED_SIZE_REJECTION']
    if c['base']%4096 or c['size']%4096:ids+=['EXACT_BASE_SUBTRACTION']
    return ids
