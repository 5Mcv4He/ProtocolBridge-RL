"""Regenerate and independently replay acceptance controls for the cross-generation panel."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import require,freeze,read,digest
from . import suite,workbench

PANEL = suite.ROOT/'standard-checks.jsonl'
PIN = '783fbe2716f6e0684222dbba95dd08a52b5cefd273162bc50689fc3b1b369e67'


def controls(item):
    bank = workbench.BANKS[item['bank']]
    if bank.stem=='properties':
        return 'reference','phase'
    if bank.stem=='waveforms':
        return bank.engine.design.LEGAL[0],bank.engine.design.FAULTS[0]
    if bank.stem in ('isolate','mapping'):
        return 'answer','repair' if bank.stem=='mapping' else 'partial'
    return bank.engine.design.LEGAL[0],bank.engine.design.STARTS[-1]


def challenge(work,prefix):
    rows = suite.roster()
    packages = {}
    suite.validate(rows,packages)
    for item,(m,files,g,replay) in suite.prepare(rows,work,prefix):
        key = item['key']
        targets = [('start',files[m['deliverable']],None)]
        if item['source']=='current':
            for label,expect in zip(controls(item),(1,0),strict=True):
                path = work/key/(label+'.input')
                path.write_bytes(packages[item['config']].source(label).encode())
                targets.append((label,path,expect))
        for label,path,expect in targets:
            root = work/key/label
            sha = digest(path)
            r = g.grade(path,root,'terminal')
            require(sha==digest(path) and r==replay(g,root,'terminal',sha) and
                    (r['reward']!=1 if expect is None else r['reward']==expect and
                     r['category']!='compile_error'),'Unstable or vacuous control')
            yield dict(key=key,control=label,source=sha,category=r['category'],reward=r['reward'])


def validate():
    require(digest(PANEL)==PIN,'Invalid evidence digest')
    results = list(read(PANEL))
    legacy = []
    for item in suite.roster():
        cases = [r for r in results if r['key']==item['key']]
        start, = [x for x in cases if x['control']=='start']
        require(start['source']==item['slot']['initial'] and start['reward']!=1,'Solved start')
        if item['source']=='legacy':
            legacy.append(item)
            require(len(cases)==1,'Unexpected control')
        else:
            good,bad = controls(item)
            require(len(cases)==3 and [(r['control'],r['reward']) for r in cases[1:]]==
                    [(good,1),(bad,0)] and cases[-1]['category']!='compile_error','Missing controls')
    suite.panel_check.validate(legacy)
    require(len(results)==3*len(suite.roster())-2*len(legacy),'Excess controls')
    return len(results)


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('work',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--prefix',type=Path)
    args = p.parse_args()
    print(freeze(args.out,challenge(args.work,args.prefix)))
