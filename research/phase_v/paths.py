"""Compile source-bound acceptance controls and reconcile terminal industrial evidence."""
from argparse import ArgumentParser
from pathlib import Path
from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import require, freeze, read, digest
from task_families.transaction_paths.verify import Grade, design, score, ports


def examples(stages=tuple(score.STAGES)):
    for c in design.objects():
        grade = Grade(c)
        controls = {k:c.source(k) for k in design.LEGAL+design.STARTS[2:]}
        if c.observer:
            for b,label in enumerate(('silent','constant')):
                controls[label] = c.header+f'assign bad = {b};\nendmodule\n'
        for stage in stages:
            m = score.material(c,stage)
            for kind,source in controls.items():
                require(not grade.policy(source),'Source outside approved subset')
                rtl = ports.strip_comments(source)
                info = dict(task=c.name,control=kind,stage=stage,spec=fingerprint(c.spec()),
                            source=fingerprint(rtl),bench=fingerprint(m[0]),
                            vectors=fingerprint(m[1]),length=m[2])
                yield info,m,rtl


def verify(info,result):
    if info['control'] in design.LEGAL:
        require(observation(result)==dict(status='pass',observations=info['length']),
                'Incomplete positive control')
    else:
        require(result['status']=='counterexample' and result['check']=='pins' and
                0<=result['index']<info['length'] and result['actual']!=result['expected']
                and set(result['actual'])<={'0','1'}, 'No determinate counterexample')
        if info['control'] in ('silent','constant'):
            require(result['actual']==str(int(info['control']=='constant')),'Unexpected alarm')
        elif info['task'].startswith('queue_') and info['control']!='ordering':
            require(result['index']==4,'Expected full simultaneous exchange')


def run(prefix):
    for info,mat,rtl in examples():
        result = challenge.simulate(prefix,mat,rtl)
        verify(info,result)
        yield dict(info,**result)


def audit(opened,industrial,prefix=None,replay=False):
    terminal = {}
    for (info,mat,src),r in zip(examples(),read(opened),strict=True):
        require(info.items()<=r.items(),'Control input drift')
        verify(info,r)
        if replay:
            require(observation(challenge.simulate(prefix,mat,src))==observation(r),'Replay drift')
        if info['stage']=='terminal':
            terminal[r['task'],r['control']] = r
    for row in read(industrial):
        peer = terminal.pop((row['task'],row['control']))
        require(all(row[k]==peer[k] for k in ('stage','bench','source','vectors','length','spec'))
                and all(row[k+'_exit']==0 and row[k+'_seconds']>0 and len(row[k+'_sha256'])==64
                        for k in ('compile','run')) and observation(row)==observation(peer),
                'Cross-tool divergence')
    require(not terminal,'Missing industrial checks')


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('opened',type=Path)
    p.add_argument('--industrial',type=Path)
    p.add_argument('--prefix',type=Path)
    args = p.parse_args()
    if args.industrial:
        audit(args.opened,args.industrial,args.prefix,True)
        print(digest(args.industrial))
    else:
        print(freeze(args.opened,run(args.prefix)))
