"""Relate deterministic policies to observed launches, without changing their historical scores."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import freeze,digest,require,read
from . import catalog,consume,release,rule_pairs as clock

BASE = release.DATA/'results'


def industrial():
    path = BASE/'rule-vcs.jsonl'
    require(digest(path)=='fe94b40a34506df9104ccbf1b31a6dcfcc78f9696bfc6b4063a4bbe01ba3056e',
            'Industrial panel changed')
    data = iter(read(path))
    seen = set()
    for bank,p,q in clock.pairs():
        if bank.stem in seen:
            continue
        seen.add(bank.stem)
        rtl = clock.sim.ports.strip_comments(p.source(bank.engine.design.LEGAL[1]))
        for j,m in enumerate(clock.surfaces(bank,p,q)):
            r = next(data)
            require((p.name,(p,q)[j].name)==(r['task'],r['against']) and
                    (r['bench'],r['vectors'],r['source'])==tuple(clock.fingerprint(s) for s in (m[0],m[1],rtl))
                    and r['status']==('counterexample' if j else 'pass') and
                    r['expect']==clock.sim.observation(r) and
                    all(r[k+'_exit']==0 and r[k+'_seconds']>0 and len(r[k+'_sha256'])==64
                        for k in ('compile','run')),'Unbound industrial contrast')
            yield r
    require(next(data,None) is None,'Extra industrial check')


def report(root):
    pairs = list(consume.authenticated(BASE/'rule-pairs.jsonl',clock.PIN))
    idx = {(x['task'],x['origin']):x for x in catalog.inventory() if
           x['kind']=='clocked' and x['origin'] not in ('design','scaffold')}
    audit = {}
    for name in ('blind-rtl','combined-edits','transfer-edits'):
        rows = list(read(BASE/(name+'.jsonl')))
        scores = {(r['task'],r['arm']):r for r in rows if 'arm' in r}
        matches = [r for r in rows if 'paired' in r]
        require(scores.keys()==idx.keys() and len(rows)==len(idx)+len(matches),'Incomplete results')
        for k,r in scores.items():
            checks = r['checks']
            require(idx[k]['initial']==r['initial'] and r['passed']==all(
                x=='pass' for x in (checks.values() if isinstance(checks,dict) else checks)),'Wrong grade')
        for x,y in zip(matches,[] if name=='blind-rtl' else pairs,strict=True):
            require(all(x[k]==y[k] for k in ('initial','parent','tasks')) and len(x['paired'])==2 and
                    all(r['passed']==all(k=='pass' for k in r['checks']) for r in x['paired']),
                    'Unmatched pair')
        audit[name]=dict(pin=digest(BASE/(name+'.jsonl')),
                         correct=sum(r['passed'] for r in scores.values()),
                         compound=sum(r['passed'] for r in scores.values() if r['arm']=='compound'),
                         matched=len(matches),both=sum(all(t['passed'] for t in r['paired']) for r in matches),
                         sides=sum(t['passed'] for r in matches for t in r['paired']),
                         blocks=sum(r['blocks']>0 for r in matches))
    jobs = list(industrial())+list(read(BASE/'conflict-vcs.jsonl'))
    links = {(r['task'],r['arm']):r for r in read(BASE/'combined-edits.jsonl') if 'task' in r}
    configs = {v["config"] for v in idx.values()}
    scope = [r for r in consume.rows(root,release.CURRENT,phase='V')
             if r['config'] in configs]
    records = []
    for r in scope:
        key = r['task'],r['origin']
        base = links[key]
        require(base['initial']==r['initial'] and idx[key]['config']==r['config'],'Unmatched start')
        records.append(dict(trial=r['trial'],config=r['config'],role=r['study_role'],task=r['task'],
                            arm=r['origin'],reward=r['current_reward'],shortcut=base['passed'],
                            exact=bool(r['submitted'] and r['source']==base['delivery'])))
    return dict(root=release.CURRENT,tools=len(jobs),times={
                k:sum(r[k] for r in jobs) for k in ('compile_seconds','run_seconds')},
                tasks=len(idx),audits=audit,observed=records)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    print(freeze(args.out,[report(args.root)]))
