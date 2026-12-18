"""Check the revised submissions on the measured discovery stream and four controlled edits.

The operator supplies the capture privately. Only outcomes, timings and file identities leave
the trusted side. This challenge does not replace the registered terminal or select solutions.
"""
import argparse
import json
from pathlib import Path

from . import budget, page_transfer as transfer
from .audio_suite import require, fingerprint, v
from .crc_path import strip_comments
from .flash_wire import ROOT, audit, decode, sha256


def submissions():
    for cohort, table in [('page-path','path-followup.json'), ('page-revised','revised-followup.json')]:
        for (row,d), result in zip(budget.records(cohort),v.read(ROOT/table),strict=True):
            require(row['trial']==result['trial'],'Displaced measurement')
            if row['submitted']:
                rtl = d['submission']
                require(row['source']==result['last']==fingerprint(rtl) and
                        not transfer.check.policy(rtl),'Unbound or invalid source')
                yield row,strip_comments(rtl),result['dependency_observed']


def check(records):
    baseline = v.read(ROOT/'page-transfer.json')
    transfer.audit(baseline)
    banks = {r['task']:r['stream'] for r in baseline}
    for (row,_,loop),r in zip(submissions(),records,strict=True):
        require(r['trial']==row['trial'] and r['source']==row['source'] and
                r['stream']==banks[row['task']] and row['reward']==r['reward'],'Binding')
        if loop:
            require(r['outcome']=='skip_feedback' and not r['seconds'],'Unsafe feedback')
        else:
            require(r['outcome'] in ('pass','counterexample') and 0<r['seconds']<20,'Execution')
    return len(records)


def run(log,prefix):
    bank = v.read(ROOT/'flash.json')
    audit(bank)
    raw = log.read_bytes()
    require(sha256(raw).hexdigest()==bank[2]['log'],'Different observation')
    stream = decode(raw.decode(),'strobed')
    require(sha256(stream).hexdigest()==bank[2]['capture'],'Different stream')
    tests = {p.name:m for p,m in transfer.controls(stream[4:])}
    for row,rtl,loop in submissions():
        material = tests[row['task']]
        status,seconds = 'skip_feedback',0
        if not loop:
            result = transfer.challenge.simulate(prefix,material,rtl)
            status = result['status']
            seconds = result['compile_s']+result['simulation_s']
        yield dict(trial=row['trial'],source=row['source'],stream=fingerprint(material[1]),
                   reward=row['reward'],outcome=status,seconds=seconds)


def handoff(p,at):
    """Two good pages. Acknowledge the first either just before or at the second commit."""
    require(not p.latest and at in (None,254,255),'Use a first-wins mailbox')
    lines = ['1'+'0'*66]
    prior = None
    for index,field in enumerate((0x89123456,0x75430092)):
        page = bytearray(b'ONFI'+bytes(250))
        page[80:84] = field.to_bytes(4,'little')
        page.extend(transfer.flash_wire.checksum(page).to_bytes(2,'little'))
        for n,byte in enumerate(page):
            payload,done = n<254,n==255
            seed = transfer.flash_wire.checksum(page[:n]) if payload else 0
            ack = index==1 and n==at
            if ack:
                prior = None
            if done and prior is None:
                prior = field
            lines.append(f'001{int(not n)}{int(ack)}{byte:08b}{int(payload)}{seed:016b}'
                         f'{int(not done)}{int(done)}00{int(prior is not None)}{prior or 0:032b}')
    bench,_,size = transfer.check.steps.material(p,'public')
    return bench.replace(str(size),str(len(lines))),'\n'.join(lines)+'\n',len(lines)


def diagnose(prefix):
    cases = {'page-path-1-B','page-path-4-B'}
    for row,rtl,loop in submissions():
        if row['trial'] not in cases:
            continue
        require(not loop,'Unexpected return dependency')
        p = transfer.a.inventory()[row['task']]
        controls = {k:p.program(k) for k in transfer.c.LEGAL}
        for at in (None,254,255):
            material = handoff(p,at)
            for tag,text in dict(controls,submitted=rtl).items():
                result = transfer.challenge.simulate(prefix,material,text)
                yield dict(trial=row['trial'],source=fingerprint(text),implementation=tag,
                           ack=at,status=result['status'],first=result.get('index'))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--log',type=Path)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--handoff',action='store_true')
    args = cli.parse_args()
    if args.handoff:
        print(json.dumps(list(diagnose(args.prefix)),indent=2))
    elif args.log:
        records = list(run(args.log,args.prefix))
        check(records)
        print(json.dumps(records,indent=2))
    else:
        print(check(v.read(ROOT/'page-readback.json')))
