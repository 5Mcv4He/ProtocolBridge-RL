"""Transfer one measured parameter page to the *decoded* ingress boundary.

Operator-side only. Do not export the raw stream, vector file or mismatch
values. The observer does not attempt to reconstruct asynchronous bus timing.
"""
from . import page_suite as a, flash_wire
from .page_suite import check,c,v,require,fingerprint
from research.phase_ii import challenge
from pathlib import Path
import json


def controls(body):
    require(flash_wire.valid(body),'Expected measured page')
    pages = [body]
    field = int.from_bytes(body[80:84],'little')
    for pos,fix in [(80,True),(80,False),(0,True),(0,False)]:
        x = bytearray(body)
        x[pos] ^= 1
        if fix:
            x[-2:] = flash_wire.checksum(x[:-2]).to_bytes(2,'little')
        pages.append(bytes(x))
    for p in c.targets():
        lines = ['1'+'0'*66]
        prior = None
        for data,error in zip(pages,[0,0,1,2,3],strict=True):
            for n,byte in enumerate(data):
                body_time = n<254
                seed = flash_wire.checksum(data[:n]) if body_time else 0
                done = int(n==255)
                if done:
                    if not error and (prior is None or p.latest):
                        prior = field if data==body else field^1
                    if error and p.invalidate:
                        prior = None
                lines.append(f'001{int(n==0)}0{byte:08b}{int(body_time)}{seed:016b}'
                             f'{1-done}{done}{error*done:02b}{int(prior is not None)}{prior or 0:032b}')
        bench = check.steps.material(p,'public')[0].replace(
            str(check.steps.material(p,'public')[2]),str(len(lines)))
        yield p,(bench,'\n'.join(lines)+'\n',len(lines))


def transfer(log,prefix):
    proof = v.read(flash_wire.ROOT/'flash.json')
    flash_wire.audit(proof)
    raw = log.read_bytes()
    require(flash_wire.sha256(raw).hexdigest()==proof[2]['log'],'Unverified capture')
    stream = flash_wire.decode(raw.decode(),'strobed')
    require(flash_wire.sha256(stream).hexdigest()==proof[2]['capture'],'Different read')
    for p,material in controls(stream[4:]):
        for k in c.LEGAL+c.FAULTS:
            rtl = p.program(k)
            r = challenge.simulate(prefix,material,rtl)
            require(r['status']==('pass' if k in c.LEGAL else 'counterexample'),'Unexpected outcome')
            yield dict(task=p.name,label=k,source=fingerprint(rtl),bank=proof[2]['capture'],
                       compile_s=r['compile_s'],run_s=r['simulation_s'],outcome=r['status'],
                       first=r.get('index'),receipt=v.api.digest(r),stream=fingerprint(material[1]))


def audit(records):
    proof = v.read(flash_wire.ROOT/'flash.json')
    flash_wire.audit(proof)
    timing = []
    expected = dict(linear=None,parallel=None,seed=1,tail=256,dual=256,header=1024,commit=512,isolation=83)
    keys = [(p,k) for p in c.targets() for k in c.LEGAL+c.FAULTS]
    seals = set()
    streams = {}
    for (p,k),r in zip(keys,records,strict=True):
        require(r['task']==p.name and r['label']==k and r['source']==fingerprint(p.program(k))
                and r['outcome']==('pass' if k in c.LEGAL else 'counterexample')
                and r['first']==expected[k] and r['bank']==proof[2]['capture']
                and all(0<r[f]<10 for f in ('run_s','compile_s'))
                and len(r['receipt'])==len(r['stream'])==64,'Transfer mismatch')
        require(streams.setdefault(p.name,r['stream'])==r['stream'],'Changed stimulus')
        timing.append(r['run_s']+r['compile_s'])
        seals.add(r['receipt'])
    require(len(seals)==64,'Repeated transfer')
    return dict(runs=len(keys),seconds=round(sum(timing),3))


if __name__=='__main__':
    print(audit(v.read(flash_wire.ROOT/'page-transfer.json')))
