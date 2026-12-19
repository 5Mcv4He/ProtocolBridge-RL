"""Independent finite signatures and adjacent edit differences. Never changes labels."""
from collections import Counter,defaultdict
from functools import lru_cache
from itertools import combinations, product
import re
from . import faults,consumer
from .matched import require,fingerprint
from .progress import patterns,information


@lru_cache(None)
def oracle(task):
    p = faults.a.inventory()[task]
    gates = [(op,args.split(',')) for op,args in re.findall(
        r' (\w+) cell_\d+\(([^()]+)\);',p.netlist())]
    require(gates and len(gates)==len(p.gates),'Incomplete netlist')

    def logic(text):
        wires = dict(zip(p.pins,map(int,text),strict=True))
        for op,(output,*inputs) in gates:
            b = [wires[k] for k in inputs]
            wires[output] = int({'and':all(b),'or':any(b),'not':not b[0],
                                 'xor':sum(b)%2,'xnor':1-sum(b)%2}[op])
        return ''.join(str(wires[k]) for k in p.outputs)

    table = {''.join(t):logic(t) for t in product('01',repeat=len(p.pins))}
    masks = {}
    for text,result in table.items():
        visible = set()
        for i,pin in enumerate(p.pins):
            opposite = str(1-int(text[i]))
            if table[text[:i]+opposite+text[i+1:]]!=result:
                visible.add((pin,opposite))
        for pin,bit in zip(p.outputs,result,strict=True):
            visible.add((pin,str(1-int(bit))))
        masks[text] = frozenset(visible)
    sites = set(product(p.pins+p.outputs,'01'))
    require(set.union(set(),*masks.values())==sites,'Unobservable site')
    # Shortest path to full coverage via unions of unique detection sets.
    frontier = {frozenset()}
    for distance in range(1,len(sites)+1):
        frontier = {s|e for s in frontier for e in set(masks.values())}
        if sites in frontier:
            break
    require(sites in frontier and distance==len(faults.a.c.optimum(p)),'Minimum drift')
    return table,masks,distance


def obligations(slot,text):
    """A set of unmet obligations, or None if the submission does not parse."""
    goal = slot['origin']
    if slot['kind']=='byte_walk':
        rows = patterns.parse(text,goal)
        if rows is None:
            return None
        codes = list(zip(*(patterns.analytic(c) for c in rows),strict=True))+[(0,)*len(rows)]
        pairs = combinations(range(6),2) if goal!='detect' else [(j,5) for j in range(5)]
        return {(i,j) for i,j in pairs if codes[i]==codes[j]}
    p = faults.a.inventory()[slot['task']]
    rows = faults.decode(p,goal,text)
    if rows is None:
        return None
    table,masks,n = oracle(slot['task'])
    failures = set()
    if goal!='predict':
        detected = set().union(*(masks[x] for x,_ in rows))
        failures.update(set(product(p.pins+p.outputs,'01'))-detected)
        if len(rows)>n*(2 if goal=='cover' else 1):
            failures.add('capacity')
    if goal=='predict':
        for i,(x,y) in enumerate(rows):
            failures.update((i,j) for j,(a,b) in enumerate(zip(table[x],y,strict=True)) if a!=b)
    if goal=='joint' and any(table[x]!=y for x,y in rows):
        failures.add('truthful_responses')
    return failures


def audit(doc):
    slot = doc['slot']
    stats = Counter()
    text = doc['initial'][doc['task']['deliverable']]
    last = obligations(slot,text)
    for e in doc['trace']:
        if not e['executed']:
            continue
        a = e['action']
        if a['tool']=='edit' and text!=a['content']:
            text = a['content']
            now = obligations(slot,text)
            if last is not None and now is not None:
                stats['comparable'] += 1
                stats['fixed_some'] += bool(last-now)
                stats['lost_some'] += bool(now-last)
                stats['tradeoff'] += bool(last-now and now-last)
                stats['solved'] += bool(last and not now)
                stats['same_signature'] += last==now
            if last is not None and now is None:
                stats['invalidated'] += 1
            last = now
        if a['tool']=='test':
            z = e['observation']
            expected = 'INVALID' if last is None else 'FAIL' if last else 'PASS'
            require(z['status']==expected and z['source_sha256']==fingerprint(text),'Public mismatch')
            expected_info = (information(slot,text) if slot.get('policy')=='counts'
                             and expected=='FAIL' else None)
            require(z.get('objective_counts')==expected_info,'Unexpected disclosure')
            if expected_info and e['observation_delivered']:
                stats['delivered_counts'] += 1
    if 'submission' in doc:
        reward = None if last is None else int(not last)
        require(text==doc['submission'] and doc['terminal']['reward']==reward,'Disputed grade')
        stats['rechecked'] += 1
    return stats


def summary(names):
    stats = defaultdict(Counter)
    seen = set()
    for name in names:
        for r,d in consumer.read(name,seen):
            k = '/'.join([name,r['activity'],d['slot'].get('policy','class')])
            stats[k]['starts'] += 1
            stats[k].update(audit(d))
    return dict(stats)


if __name__=='__main__':
    import json,sys
    print(json.dumps(summary(sys.argv[1:]),indent=2))
