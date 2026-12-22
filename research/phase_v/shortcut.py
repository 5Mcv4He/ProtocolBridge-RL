"""Blind controls and ambiguity diagnostics. No training, sampling or reward changes."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
import re

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze,require
from . import catalog,conflicts as cf,consume,release,semantics as sem
from .conflicts import design


def ambiguity(rows,field,target):
    """Within-catalog identification only. A singleton rule is not a solution."""
    bins = defaultdict(Counter)
    for r in rows:
        bins[r[field]][r[target]] += 1
    return dict(classes=len(bins),unique=sum(sum(c.values()) for c in bins.values() if len(c)==1),
                lookup_ceiling=sum(max(c.values()) for c in bins.values()))


def exposure(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r['family']].append(r)
    for family,items in sorted(groups.items()):
        names = ['initial','file','task','origin','key','spec']
        yield dict(family=family,n=len(items),tasks=len({x['task'] for x in items}),
                   specs=len({x['spec'] for x in items}),
                   files={k:dict(v) for k,v in by_file(items).items()},
                   identification={k:ambiguity(items,k,'spec') for k in names})


def by_file(items):
    found = defaultdict(Counter)
    for row in items:
        found[row['file']][row['activity']] += 1
    return found


def history(root):
    groups = defaultdict(list)
    for r in consume.rows(root,release.CURRENT):
        groups[r['phase']].append(r)
    for phase,rows in sorted(groups.items()):
        # Remove repeat exposures. Do not posit missing historic fields.
        values = {(r.get('initial'),r.get('spec')) for r in rows if r.get('initial') and r.get('spec')}
        cells = [dict(initial=a,spec=b) for a,b in values]
        yield dict(phase=phase,records=len(rows),inputs=len(cells),
                   missing=sum(not (r.get('initial') and r.get('spec')) for r in rows),
                   identification=ambiguity(cells,'initial','spec'))


def shape(node,leaf=False):
    if isinstance(node,str):
        return node if leaf else '*'
    if node[0]=='~':
        return shape(node[1],leaf)
    return (node[0],shape(node[1],leaf),shape(node[2],leaf))


def blind(inputs,outputs,text):
    """Post-hoc deterministic policies. No object, task, target, position or test feedback."""
    yield 'copy',text
    # A frequent missing gate in legacy controls. Exploits informative names.
    gated = text
    if 'ready' in inputs and 'ready' not in text:
        gated = re.sub(r'\bvalid\b','(valid & ready)',text)
    if 'sample' in inputs and 'sample' not in text:
        gated = gated.replace("1'b1",'sample')
        gated = re.sub(r'\bselected\b','(selected & sample)',gated)
    yield 'qualifier',gated
    # Reverse the first output after reset qualification, without looking at its name.
    pattern = r'(assign\s+'+outputs[0]+r'\s*=\s*~rst\s*&\s*)([^;]+);'
    yield 'negate_first',re.sub(pattern,lambda m:m[1]+'~('+m[2]+');',text)
    # Interface-only default. Same answer for all policies and starts.
    yield 'zeros',''.join(f"assign {o} = 1'b0;\n" for o in outputs)


def starters():
    for bank in catalog.controllers().values():
        for i,s,p in bank.catalog():
            raw = p.source(s['origin'])
            require(fingerprint(raw)==s['initial'] and fingerprint(p.spec())==s['spec'],'Starter drift')
            yield bank.stem,p,s['origin'],raw
    for p in design.cells():
        for arm in design.ARMS:
            yield 'conflict',p,arm,p.source(arm)


def measured():
    for bank,p,arm,text in starters():
        answers = dict(blind(p.inputs,p.outputs,text))
        gold = cf.truth(p)
        fn = p.space.signature
        row = dict(bank=bank,object=p.family,task=p.name,arm=arm,initial=sem.key(text),
                   interface=p.space.interface,behavior=fn(gold),blind={})
        if arm not in ('blank','complete'):
            syntax = design.d.parse(p,text.encode())
            row.update(tree=sem.key([shape(t) for t in syntax]),
                       named=sem.key([shape(t,True) for t in syntax]),fault=fn(p.space.run(syntax)))
        for k,response in answers.items():
            try:
                row['blind'][k] = int(cf.behavior(p,response)==gold)
            except design.d.logic.Invalid:
                row['blind'][k] = None
        yield row


def audit(rows):
    for bank in sorted({x['bank'] for x in rows}):
        subset = [x for x in rows if x['bank']==bank and 'tree' in x]
        matched = [dict(x,condition=(x['interface'],x['tree'])) for x in subset]
        yield dict(bank=bank,repairs=len(subset),
                   distinct={k:len({x[k] for x in subset}) for k in ('behavior','fault','object','initial')},
                   identify={k:ambiguity(matched,k,'behavior') for k in ('initial','tree','named','condition','fault')},
                   blind={k:dict(passed=sum(x['blind'][k]==1 for x in subset),
                                  invalid=sum(x['blind'][k] is None for x in subset)) for k in subset[0]['blind']})


def observations(root):
    """Use all three historical launches per controller. Pair by recorded round, not best of k."""
    data = {i['config']:(s,p) for bank in catalog.controllers().values() for i,s,p in bank.catalog()}
    groups = defaultdict(list)
    for r in consume.rows(root,release.CURRENT,phase='V'):
        if r['config'] in data:
            s,p = data[r['config']]
            require(r['initial']==s['initial'] and r['task']==p.name,'Wrong controller')
            groups[p.name,s['origin']].append(r)
    require(len(groups)==len(data) and all(len(g)==3 for g in groups.values()),'Panel drift')
    for task in sorted({k for k,a in groups}):
        arms = sorted(a for k,a in groups if k==task)
        if len(arms)<2:
            continue
        require(len(arms)==2,'Expected paired starts')
        for pair in zip(*(sorted(groups[task,a],key=lambda r:r['trial']) for a in arms),strict=True):
            require(len({r['trial'].rsplit('-',1)[0] for r in pair})==1,'Misaligned rounds')
            yield dict(task=task,arms=arms,trials=[r['trial'] for r in pair],
                       rewards=[r['current_reward'] for r in pair],
                       both=all(r['current_reward']==1 for r in pair))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,help='Authenticated joint/revised folder')
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    scores = list(measured())
    freeze(args.out,[dict(root=release.CURRENT,history=list(history(args.root)),
                          catalog=list(exposure(catalog.extended_inventory())),scores=scores,
                          summary=list(audit(scores)),observed=list(observations(args.root)))])
