"""Reduce completed pin tests under a tighter tester budget; screen for feasible deletions."""
from dataclasses import asdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from random import Random
import json
import tempfile

from . import consumer,faults,preservation,progress
from .matched import v,require,fingerprint

GATE = consumer.ROOT/'trim-controls.json'
POLICIES = ('class','fault_map')


def subsequence(old,new):
    cursor = iter(old)
    return all(x in cursor for x in new)


@lru_cache(None)
def origins():
    result = {}
    for r,d in consumer.read('cones',set()):
        if r['activity']!='cover' or r['reward']!=1:
            continue
        p = faults.a.inventory()[r['task']]
        _,m,n = preservation.oracle(p.name)
        text = d['submission']
        words = json.loads(text)
        require(r['source']==fingerprint(text) and n<len(words)<=2*n and
                len(set(words))==len(words) and not preservation.obligations(d['slot'],text),
                'Not an overlong full-coverage set')
        options = [t for t in combinations(words,n) if
                   len(set.union(set(),*(m[x] for x in t)))==len(p.sites)]
        result[r['trial']] = (p,text,options)
    require(len(result)==20 and sum(bool(x[-1]) for x in result.values())==18,'Source drift')
    return result


def inputs():
    for p in faults.a.inventory().values():
        yield p,'blank','',None,None
    for parent,(p,text,solutions) in origins().items():
        yield p,'rewrite',text,parent,len(solutions)
        if solutions:
            yield p,'trim',text,parent,len(solutions)


def spec(p,mode):
    base = faults.spec(p,'compact')
    if mode=='trim':
        return base+"""Additional tester restriction: reduce the original input file by
deleting entries only. Preserve the original order. Insertion, substitution
and reordering fail even when the fault coverage would be sufficient.
"""
    return base


def identity():
    return {**faults.identity(),'research/phase_iv5/trim.py':v.sha(Path(__file__))}


class Grader(faults.Grader):
    def __init__(self,p,mode,initial,prefix):
        super().__init__(p,'compact',prefix)
        self.initial,self.mode = initial,mode
        self.files = identity()

    def evaluate(self,path,role):
        require(self.files==identity(),'Changed verification path')
        digest = v.sha(path)
        base = faults.Grader(self.c,'compact',self.prefix).evaluate(path,role)
        if self.mode=='trim' and base['verification_complete']:
            if not subsequence(json.loads(self.initial),json.loads(path.read_text())):
                base.update(reward=0,category='insufficient_detection')
        require(v.sha(path)==digest==base['source_sha256'],'Input changed')
        return dict(base,method='ordered-pin-compaction',mode=self.mode,
                    initial=fingerprint(self.initial),verifier=v.api.digest(self.files))


def controls(prefix=None):
    for p,mode,text,parent,size in inputs():
        ex = faults.examples(p,'compact')
        good = json.dumps(origins()[parent][2][0]) if mode=='trim' else ex[0]
        rows = json.loads(good)
        cases = [('sufficient',good,1),('lost_pin',json.dumps(rows[:-1]),0),
                 ('reversed',json.dumps(rows[::-1]),int(mode!='trim')),('format','{}',None)]
        if parent:
            cases.append(('over_capacity',text,0))
        g = Grader(p,mode,text,prefix)
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)/'patterns.json'
            for k,item,expected in cases:
                src.write_text(item)
                for role in ('public','terminal','heldout'):
                    z = g.grade(src,src.parent/(k+'-'+role),role)
                    require(z['reward']==expected and z['verification_complete']==(expected is not None),
                            'Control disagreement')
                    yield dict(task=p.name,mode=mode,initial=fingerprint(text),parent=parent,
                               alternatives=size,role=role,control=k,source=z['source_sha256'],
                               verifier=z['verifier'],spec=fingerprint(spec(p,mode)),reward=expected)


@lru_cache(None)
def catalog():
    gate = v.read(GATE)
    result = {}
    for p,mode,text,parent,n in inputs():
        info = dict(task=p.name,origin=mode,initial=fingerprint(text),kind='pin_atpg',
                    parent_trial=parent,spec=fingerprint(spec(p,mode)),
                    verifier=v.api.digest(identity()))
        rows = [r for r in gate if r['mode']==mode and r['parent']==parent and r['task']==p.name]
        require(all(all(r[k]==info[k] for k in ('initial','verifier','spec')) and r['alternatives']==n
                    for r in rows) and all({r['reward'] for r in rows if r['role']==role}=={0,1,None}
                    for role in ('public','terminal','heldout')),'Missing admission')
        key = v.api.digest(info)
        require(key not in result,'Duplicate start')
        result[key] = (dict(info,bank=v.sha(GATE),condition=key),p,text)
    return result


def panel():
    rng = Random(4557)
    bank = catalog()
    for i in range(5):
        for key in rng.sample(sorted(bank),len(bank)):
            info = bank[key][0]
            for policy in rng.sample(POLICIES,2):
                yield dict(info,trial=f"trim-{i}-{info['origin']}-{info['parent_trial'] or info['task']}-{policy}",
                           policy=policy,arm=info['origin'],feedback='category',adapter=v.sha(Path(__file__)),
                           limits=asdict(v.Limits(2,False,actions=10,requests=10)))


def materialize(slot,root,prefix=None):
    info,p,text = catalog()[slot['condition']]
    require(info.items()<=slot.items() and slot['adapter']==v.sha(Path(__file__))
            and slot['policy'] in POLICIES and slot['feedback']=='category' and
            info['bank']==v.sha(GATE),'Unknown configuration')
    root.mkdir(parents=True,exist_ok=True)
    files = {}
    for k,raw in [('spec.md',spec(p,slot['origin'])),('patterns.json',text)]:
        path = root/k
        if not path.exists():
            path.write_bytes(raw.encode())
        require(v.sha(path)==fingerprint(raw),'Changed input')
        files[k] = path
    return (dict(task_id=p.name,deliverable='patterns.json'),files,
            Grader(p,slot['origin'],text,prefix),Grader.replay)


def fault_map(slot,text):
    _,masks,_ = preservation.oracle(slot['task'])
    words = json.loads(text)
    p = faults.a.inventory()[slot['task']]
    order = list(p.pins+p.outputs)
    return dict(pins=order,columns='each pin stuck 0 then 1, in order; 1 means detected',
                detections=[''.join(str(int((p,b) in masks[x])) for p in order for b in '01')
                            for x in words])


def attach(session,slot):
    from research.phase_iii import observe
    observe.attach(session,slot)
    require(slot['policy'] in POLICIES,'Unknown feedback')
    if slot['policy']=='class':
        return
    base = session.handle

    def handle(action):
        result = base(action)
        if action.get('tool')=='test' and result.get('status')=='FAIL':
            path = session.work/session.filename
            require(v.sha(path)==result['source_sha256'],'Stale measurement')
            result['public_fault_map'] = fault_map(slot,path.read_text())
            v.save(session.out/'trace.json',session.trace)
        return result
    session.handle = handle


def adapters():
    live,replay = progress.adapters()
    live.attach = replay.attach = attach
    return live,replay
