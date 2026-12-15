"""Bounded stimulus languages over existing verified designs.

Every row is an actual event. Only validated integers enter the fixed benches.
"""
import json
from pathlib import Path
from task_families.apb_register_v1 import contract as apb, generate as registers
from task_families.ahb_to_apb_v1 import contract as ahb, generate as bridges
from task_families.register_faults_v1 import ROOT, sha, read

LEGAL = ('direct','alternate')


def controls(c):
    if 'registers' in c:
        regs = apb.validate(c)['registers']
        keys = ['ignore_strobe','reverse']
        if any(x['access']=='w1c' for x in regs):
            keys.append('w1c_rw')
        if any(x['access']=='ro' for x in regs):
            keys.append('ro_write')
        if any(x['access']=='rw' and x['write_mask'] != 0xffffffff for x in regs):
            keys.append('reserved_write')
        return tuple(keys)
    if 'base' in c:
        ahb.validate(c)
        # Without translation, global and local nodes coincide at base zero.
        return ('xor4',) + (('global',) if c['base'] else ()) + (
            ('all_bytes','unaligned_local') if 1 in c['transfer_bytes'] else ())
    if (set(c) != {'depth','task_id'} or type(c['depth'])!=int or c['depth'] not in (2,3,5)
            or c['task_id'] != 'fifo_checker_d%d_v1'%c['depth']):
        raise ValueError('Unqualified object')
    return ('reject_full_exchange','no_identity_check','compare_new_id','clear_error_on_idle')


def parse(c,raw):
    controls(c)
    if len(raw)>1024:
        raise ValueError('Size')
    rows = json.loads(raw.decode('utf8'))
    fifo = 'depth' in c
    if type(rows)!=list or not 1<=len(rows)<=(16 if fifo else 8):
        raise ValueError('Event count')
    for r in rows:
        if type(r)!=list or any(type(n)!=int or not 0<=n<2**32 for n in r):
            raise ValueError('Unsigned integers only')
        if fifo:
            if len(r)!=3 or r[0]>4 or max(r[1:])>255:
                raise ValueError('FIFO event')
        elif 'registers' in c:
            if len(r)!=3 or r[0] not in {x['address'] for x in c['registers']} or r[1]>15:
                raise ValueError('Register write')
        elif len(r)!=2 or not ahb.map_request(c,*r,True)['apb']:
            raise ValueError('Mapped aligned writes only')
    return rows


def substitute(text,before,after):
    if text.count(before)!=1:
        raise ValueError('Mutation anchor missing or ambiguous')
    return text.replace(before,after)


def rtl(c,kind):
    if kind not in LEGAL+controls(c):
        raise ValueError('Unknown control')
    if 'depth' in c:
        folder=ROOT/'tasks'/c['task_id']
        name={'direct':'reference.sv','alternate':'alternate.sv'}.get(kind,'controls/'+kind+'.sv')
        if sha(folder/name)!=read(folder/'generation.json')['files'][name]:
            raise ValueError('FIFO source changed')
        return (folder/name).read_text()
    if 'registers' in c:
        if kind=='reverse':
            return registers.rtl(c).replace('pstrb[bitnum/8]','pstrb[3-bitnum/8]')
        return registers.rtl(c,packed=kind=='alternate',fault=None if kind in LEGAL else kind)
    text = bridges.reference(c,registered=kind=='alternate',fault={'xor4':1,'all_bytes':2}.get(kind,0))
    if kind in ('global','unaligned_local'):
        return substitute(text,"((haddr-BASE)&32'hfffffffc)",
                          "(haddr&32'hfffffffc)" if kind=='global' else '(haddr-BASE)')
    return text


def predict(c,rows,kind):
    """Whole event trace. Independent lane enumeration and Python FIFO ledger."""
    if kind not in LEGAL+controls(c):
        raise ValueError('Unknown prediction')
    out=[]
    if 'registers' in c:
        regs={r['address']:r for r in c['registers']}
        state={a:r['reset'] for a,r in regs.items()}
        for address,en,data in rows:
            r=regs[address]
            mode=r['access']
            if mode=='w1c' and kind=='w1c_rw':
                mode='rw'
            bits=r['write_mask']
            if (kind=='reserved_write' and mode=='rw') or (mode=='ro' and kind=='ro_write'):
                bits=0xffffffff
            lanes=sum(255<<(8*i) for i in range(4) if
                      kind=='ignore_strobe' or en & (1<<(3-i if kind=='reverse' else i)))
            update=bits & lanes
            old=state[address]
            state[address]=old & ~(update & data) if mode=='w1c' else (old & ~update)|(update & data)
            out.append(state[address])
    elif 'base' in c:
        for address,n in rows:
            m=ahb.map_request(c,address,n,True)
            a=m['address']
            if kind=='global':
                a=address//4*4
            elif kind=='xor4':
                a^=4
            elif kind=='unaligned_local':
                a=address-c['base']
            out.append(a*16+(15 if kind=='all_bytes' else m['strobe']))
    else:
        queue=[]
        error=False
        for op,new,old in rows:
            if op==4:
                queue.clear()
                error=False
            elif not op and kind=='clear_error_on_idle':
                error=False
            elif not error:
                push,pop=op&1,op&2
                full=len(queue)==c['depth']
                if pop and not queue:
                    error=True
                elif push and full and (not pop or kind=='reject_full_exchange'):
                    error=True
                elif pop and kind!='no_identity_check' and old!=(new if kind=='compare_new_id' else queue[0]):
                    error=True
                else:
                    if pop:
                        queue.pop(0)
                    if push:
                        queue.append(new)
            out.append(int(error))
    return tuple(out)
