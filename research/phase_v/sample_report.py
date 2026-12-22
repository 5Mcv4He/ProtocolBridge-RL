"""Compare closed-library controls across unchanged terminal and holdout grades."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from research.phase_iv6.coverage import digest, freeze, read, require
from research.phase_ii.audit import fingerprint
from . import diagnostic, sample_data, sample_entry, sample_equivalence

DATA = sample_entry.DATA
FILES = ('blind', 'neutral', 'masked')
PINS = ('6de8a7cf5efab2a28e42fbfd1f00bd742c6e05562285e589ad74791c6fd4e7e4',
        '39b28ee026d7cb325335f11f9685ab496d1ef2c244447852d399a62dbb6d2d82',
        '71de98d2c432178e6bc221cb927cb302cf5605fe3d25b185b29b88c7c6a15d35')


def compare(paths):
    controls = diagnostic.register(samples=True)
    variants = diagnostic.register(common=True)
    groups = defaultdict(dict)
    for cid, (_,_,slot,job) in controls.items():
        groups[slot['initial']][cid] = fingerprint(sample_data.reference(job))
    base = {}
    for path,panel in zip(paths, ('base','common','status'), strict=True):
        lookup = controls if panel=='base' else {k:v for k,v in variants.items() if v[0].stem==panel}
        present = set()
        requests = defaultdict(set)
        counts = defaultdict(Counter)
        for x in read(path):
            key = x['config']
            require(key in lookup and key not in present, 'Duplicate or foreign configuration')
            present.add(key)
            _, item, slot, _ = lookup[key]
            parent = item.get('parent_config',key)
            start = slot['initial']
            options = sorted(groups[start].values())
            selected = x['choice']
            visible = x['visible']
            correct = options.index(groups[start][parent])
            require(start==x['initial'] and x['options']==options and
                    len(visible)==len(options)==len(x['scores']) and
                    set(visible)<={'PASS','FAIL','INVALID'} and
                    selected==(visible.index('PASS') if 'PASS' in visible else 0) and
                    x['scores'][selected]==[x['final'],x['heldout']] and
                    [j for j,q in enumerate(x['scores']) if q==[1,1]]==[correct],
                    'Unverified selection')
            requests[start].add(x['request'])
            if panel=='base':
                base[parent] = x
            else:
                require(all(base[parent][k]==x[k] for k in ('initial','options','scores','request')),
                        'Changed source, prompt or strict result')
            for level in ('all',item['family'],item['activity'],slot['origin'],
                          'rtl' if item['file']=='target.sv' else 'stimulus',
                          'paired' if len(options)>1 else 'unique'):
                counts[level].update(rows=1, tests=len(visible), first=int(correct==0),
                                     chosen=int(correct==selected), invalid=visible.count('INVALID'),
                                     all_pass=int(all(v=='PASS' for v in visible)))
        require(present==set(lookup) and all(len(v)==1 for v in requests.values()),'Panel mismatch')
        yield dict(panel=panel, digest=digest(path), starters=len(requests), results=dict(counts))


def coverage():
    counts = Counter()
    proof = DATA/'bounded.jsonl'
    require(digest(proof)=='a86290d5cfe3a3f37adeb54aa56098554ad465f2b924920a8956449406648a04',
            'Changed bounded checks')
    for (case,_),row in zip(sample_equivalence.cases(),read(proof),strict=True):
        require(row==dict(case,solver='Yosys 0.72'),'Bounded check drift')
        counts['bounded_'+case['role']]+=1
    for r in read(DATA/'common.jsonl'):
        if r['kind'] not in ('primary','alternate','opposite'):
            counts['neutral_mutants']+=1
            counts['neutral_detected']+=int(r['reward']==0)
    for r in read(DATA/'status-open.jsonl'):
        if r['control'] not in ('primary','alternate','opposite'):
            counts['status_mutants']+=1
            counts['status_detected']+=int(r['status']=='counterexample')
    for name in ('sample','screen','status'):
        for r in read(DATA/(name+'-vcs.jsonl')):
            require(r['compile_exit']==r['run_exit']==0,'Inconclusive industrial run')
            counts['vcs']+=1
            for k in ('compile_seconds','run_seconds'):
                counts[k]+=r[k]
    return {k:round(v,3) for k,v in counts.items()}


def report():
    paths = [DATA/(name+'.jsonl') for name in FILES]
    require(tuple(map(digest,paths))==PINS,'Changed control evidence')
    return dict(offline=list(compare(paths)), gates=coverage(), model_calls=0)


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    print(freeze(p.parse_args().out,[report()]))
