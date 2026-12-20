"""Reconcile sealed launch evidence, instrumented failures and hardware tool receipts."""
import argparse
from collections import Counter
from pathlib import Path
from . import baseline, casts, descriptors as dma, edges, uart
from .coverage import ROOT, digest, read, require
from .edges import observation, fingerprint, challenge
from verifier.uart_tx import campaign_v5 as protocol

DATA = ROOT/'windows'
PILOT = '7f7e42d638e66b162b109e8509e0abfa3c0960f72195d8568684c117e56bb9fa'
PINS = {
    'check-clock':'33396b5f6b3af88a0cf0f7ee42096d43b63071307368bbab61003226fa3ae66f',
    'check-wide':'fbd54d7b19d74290cdacfbddb90f6d7bf4ee29b30773fddfa9dbd41cf23b97c9',
    'micro':'75c1dfe66cd83d242109bfd05ed418d5a0f4eb62e7b99abf50f1f0352434deae',
    'length':'5686814eb27213d5914206f97dd14be27aa301647a79f1b2cb9254a208571c02',
    'cast-preliminary':'10512da203fe901b651f9eeb7a3aec681c0575ca862b84a58607e32a86e7fc69',
}


def load(name):
    p = DATA/(name+'.jsonl')
    require(digest(p)==PINS[name],'Changed recheck')
    return list(read(p))


def bind(r,mat,src,simulate,prefix):
    require(all(r[k]==fingerprint(raw) for k,raw in
                [('bench',mat[0]),('vectors',mat[1]),('source',src)]),'Changed industrial input')
    if simulate:
        require(observation(challenge.simulate(prefix,mat,src))==r['opened'],'Open replay drift')
    if r['compile_exit']:
        require(r['industrial']==dict(status='compile_error',code='ICPD') and
                r['opened']['status']=='counterexample' and 'run_seconds' not in r,'Bad compile accounting')
        return 'compile_rejected'
    require(r['run_exit']==0 and r['industrial']['status']==r['opened']['status']
            and r['run_seconds']>0,'Simulation disagreement')
    return 'same_event' if r['industrial']==r['opened'] else 'different_event'


def target(doc):
    s = doc['slot']
    k = uart if s['trial'].startswith('frames-') else edges
    return k,next(p for p in k.design.targets() if p.name==s['task'])


def industrial(docs,simulate,prefix):
    pending = {t for t,d in docs.items() if t.startswith(('edges-','frames-'))
               and d['terminal']['reward'] is not None}
    verdicts = Counter()
    for r in load('check-wide'):
        t = r['title']
        require(t in pending and r['compile_seconds']>0,'Unknown or duplicate check')
        pending.remove(t)
        d = docs[t]
        k,p = target(d)
        code = d['submission']
        reward = d['terminal']['reward']
        require(fingerprint(code)==d['audit']['source'],'Wrong source')
        if k==uart and p.role=='tx':
            require(r['tool']=='UART VIP' and r['source']==fingerprint(code) and r['task']==p.parent
                    and r['verifier']==digest(Path(protocol.__file__).with_name('tb_v5.sv'))
                    and r['simulation_seconds']>0 and r['reward']==reward==int(r['verification_complete']),
                    'VIP result not bound')
            if reward:
                require(r['frames']==r['accepted']==r['stop_boundary']==256 and r['adjacent']==255 and
                        r['busy']==256*(28 if p.parity else 25),'Insufficient frame exposure')
            verdicts['vip_match'] += 1
        else:
            require(r['tool']=='VCS' and r['opened']['status']==('pass' if reward else 'counterexample'),
                    'Unexpected open outcome')
            verdicts[bind(r,k.score.material(p,'terminal'),uart.strip_comments(code),simulate,prefix)] += 1
    require(not pending,'Missing industrial observation')
    return verdicts


def counterfactuals(docs,simulate,prefix):
    inputs = {}
    for trial,doc in docs.items():
        if not trial.startswith('edges-') or doc['terminal']['reward'] is None:
            continue
        k,p = target(doc)
        src = doc['submission']
        if 'negedge clk' in src:
            for tag,mat,code in dma.sensitivity(p,src):
                inputs[trial+'-'+tag] = mat,code
        if trial=='edges-1-24':
            for tag,code in [('original',src),('widened',dma.widen(src))]:
                for n in (15,16):
                    inputs[f'{trial}-{tag}-{n}'] = dma.material(p,(5,20,4,n)),uart.strip_comments(code)
    checks = Counter()
    for row in load('check-clock'):
        checks[bind(row,*inputs.pop(row['title']),simulate,prefix)] += 1
    require(not inputs,'Missing experimental control')
    return checks


def review(simulate=False,prefix=None):
    index = DATA/'first.jsonl'
    rows = [r for _,group,_ in baseline.collect(DATA,index,PILOT) for r in group]
    docs = {d['slot']['trial']:d for b in read(index) for d in read(DATA/b['batch']/'records.jsonl')}
    require(len(rows)==len(docs)==87,'Window drift')
    checks = industrial(docs,simulate,prefix)
    if simulate:
        require([casts.compare(d,prefix) for d in docs.values() if
                 d['terminal']['category']=='invalid_submission']==load('cast-preliminary'),
                'Source restriction finding changed')
        controls = list(dma.controls(prefix))
        for t,d in docs.items():
            if t.startswith('edges-') and d['slot']['kind']=='stride_dma' and 'submission' in d:
                controls.append(dict(trial=t,source=d['audit']['source'],
                                     probes=dma.probe(target(d)[1],d['submission'],prefix)))
        require(controls==load('micro') and list(dma.isolate(docs['edges-1-24'],prefix))==load('length'),
                'Changed DMA evidence')
    return dict(submissions=checks,controls=counterfactuals(docs,simulate,prefix))


if __name__=='__main__':
    app = argparse.ArgumentParser(description=__doc__)
    app.add_argument('--prefix',type=Path)
    app.add_argument('--simulate',action='store_true')
    args = app.parse_args()
    print(review(args.simulate,args.prefix))
