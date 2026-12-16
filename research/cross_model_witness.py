"""From real checker errors to a paired minimal counterexample task."""
from collections import deque
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.bridge_phase.checker import WORDS, check_path, compile_table, explore, independent, unique
from research.cross_model_checkpoint import HOME, dump
from research.cross_model_v1 import exchange
from research.cross_model_v1.episode import read, save, sha
from research.cross_model_v1.transport import require

ROOT = HOME/'paired-study'
TASK = dict(task_id='phase_dual_witness_v1', deliverable='witness.json', public_tests=3)


def actual(provider):
    index = read(ROOT/'derived/inventory.json')
    name = provider+'-setup_bypass'
    meta, = [r for r in index['results'] if r['trial']==name]
    path = ROOT/'derived/training'/(name+'.json')
    require(meta['projection']==sha(path),'Changed projection')
    row = read(path)
    audit = exchange.analyze(row)
    require(audit['task']=='read_phase_setup_bypass' and audit['trial']==name and
            audit['provider']==provider and audit['reward']==meta['reward'],'Wrong trial')
    last = [e for e in row['trace'] if e['executed'] and e['action']['tool']=='edit'][-1]
    src = last['action']['content'].encode()
    h = sha256(src).hexdigest()
    require(h==last['observation']['source_sha256'],'Changed last edit')
    if audit['submitted']:
        require(row['submission'].encode()==src and audit['reward']==0,'Unexpected final')
    else:
        require(audit['reward'] is None and 'submission' not in row,'Spurious submission')
    return src, dict(trial=name,source=h,action=last['action_index'],submitted=audit['submitted'],
                     original_reward=audit['reward'],projection=sha(path))


def compare(a,b):
    """BFS over reachable pairs until either machine rejects, retaining an earliest difference."""
    seen=set()
    queue=deque([('0','0',())])
    while queue:
        left,right,path=queue.popleft()
        if (left,right) in seen:
            continue
        seen.add((left,right))
        for word in WORDS:
            x,y=a[left,word],b[right,word]
            if (x=='!')!=(y=='!'):
                return dict(distinguishes=list(path+(word,)),pairs=len(seen))
            if x!='!' and (x,y) not in seen:
                queue.append((x,y,path+(word,)))
    return dict(distinguishes=None,pairs=len(seen))


def bank():
    sources,origins = zip(*(actual(k) for k in ('deepseek','qwen')))
    tables = [compile_table(v) for v in sources]
    relation = compare(*tables)
    require(relation['distinguishes'] is None,'Not equivalent')
    return sources,tables,dict(relation=relation,origins=list(origins))


def plan_payload(src):
    contract = Path('research/bridge_phase/spec.md').read_text()
    timing = contract[contract.index('Each input word'):contract.index('Use a JSON object')]
    return ("""# Reproduce both directions of a read checker defect

Edit only `witness.json`. Diagnose the fixed monitor below. Each trace starts in idle.
Give two traces with an identical prefix and different last samples. In the first trace,
the monitor must reject a legal trace on its last sample (false alarm). In the second,
it must accept a trace whose first illegal sample is the last one (miss). Use the shortest
possible common prefix satisfying both objectives. All earlier samples must be accepted
by both the contract and the monitor. Stop at the first discrepancy.

"""+timing+"""The monitor starts in state "0". In each state scan in order, first matching pattern wins.
A dash matches either bit. A missing match or "!" rejects, any other destination accepts
and updates the state. These are the actual rules, including any mistakes.

```json
"""+src.decode().strip()+"""
```

Deliver a UTF-8 JSON object containing exactly three unique keys. `prefix` is a list
of zero through five six-bit binary strings. `false_alarm` and `miss` are six-bit
binary strings, each appended separately to that same prefix. No wildcards. Limit 1024 bytes.
""").encode()


def produce(folder):
    sources,_,info=bank()
    folder.mkdir(parents=True,exist_ok=False)
    (folder/'spec.md').write_bytes(plan_payload(sources[0]))
    save(folder/'witness.json',dict(prefix=[],false_alarm='000000',miss='000000'))
    return dict(task=TASK,inputs={p.name:sha(p) for p in sorted(folder.iterdir())},**info)


def parse(raw):
    require(len(raw)<=1024,'Length')
    obj=json.loads(raw.decode(),object_pairs_hook=unique)
    require(type(obj) is dict and set(obj)=={'prefix','miss','false_alarm'}
            and type(obj['prefix']) is list and len(obj['prefix'])<=5
            and all(type(v) is str and v in WORDS for v in [*obj['prefix'],obj['miss'],obj['false_alarm']]),
            'Malformed pair')
    return obj['prefix'],obj['false_alarm'],obj['miss']


def direct(src,words):
    """Interpret the submitted ordered rules without using the compiled transition table."""
    node='0'
    for i,word in enumerate(words):
        for pattern,dest in src[node]:
            if all(ch in ('-',bit) for ch,bit in zip(pattern,word)):
                node=dest
                break
        else:
            return i
        if node=='!':
            return i
    return None


def minimal_pairs(table):
    # Bounded to this observed family. Prove absence of solutions at each smaller depth.
    for n in range(2):
        found=[]
        for p in product(WORDS,repeat=n):
            if independent(p) is not None or check_path(table,p) is not None:
                continue
            legal_rejected=[]
            illegal_accepted=[]
            for w in WORDS:
                want=independent(p+(w,))
                got=check_path(table,p+(w,))
                if want is None and got==n:
                    legal_rejected.append(w)
                elif want==n and got is None:
                    illegal_accepted.append(w)
            found.extend((list(p),a,b) for a,b in product(legal_rejected,illegal_accepted))
        if found:
            return found
    raise ValueError('No qualified short witness')


class Grader:
    def __init__(self):
        self.sources,self.tables,_=bank()
        answers=minimal_pairs(self.tables[0])
        self.length=len(answers[0][0])
        self.solutions={tuple(p+[a,b]) for p,a,b in answers}

    def grade(self,src,out,role):
        require(role in ('public','terminal','heldout'),'Invalid role')
        raw=src.read_bytes()
        h=sha256(raw).hexdigest()
        r=dict(evaluation_role=role,source_sha256=h,category='invalid_submission',
               verification_complete=False,reward=None)
        try:
            p,a,b=parse(raw)
        except (ValueError,RecursionError):
            pass
        else:
            def reject(words):
                if role=='public':
                    return check_path(self.tables[0],words)
                return direct(json.loads(self.sources[int(role=='heldout')]),words)
            fa = independent(p+[a]) is None and reject(p+[a])==len(p)
            miss = independent(p+[b])==len(p) and reject(p+[b]) is None
            ok = fa and miss and len(p)==self.length
            if role!='public':
                require(ok==(tuple(p+[a,b]) in self.solutions),'Disagreeing witness oracles')
            r.update(category='pass' if ok else 'insufficient_detection',verification_complete=True,
                     checked=2,reward=int(ok),false_alarm_witness=fa,miss_witness=miss)
        require(sha(src)==h,'Source drift')
        out.mkdir()
        save(out/'result.json',r)
        return r


def controls():
    sources,tables,meta=bank()
    g=Grader()
    pairs=minimal_pairs(tables[0])
    require(pairs==minimal_pairs(tables[1]),'Witness set drift')
    def as_bytes(p,a,b):
        return json.dumps(dict(prefix=p,false_alarm=a,miss=b)).encode()
    p,a,b=pairs[0]
    controls={'shortest':as_bytes(p,a,b),'alternative':as_bytes(*pairs[-1]),
              'swapped':as_bytes(p,b,a),'alarm_only':as_bytes(p,a,a),'miss_only':as_bytes(p,b,b),
              'extra_reset':as_bytes(['000000']+p,a,b),'shorter':as_bytes([],a,b),
              'illegal_prefix':as_bytes(['110000']+p,a,b),'invalid':b'{}'}
    results={}
    with TemporaryDirectory() as temp:
        root=Path(temp)
        info=produce(root/'starter')
        for key,content in controls.items():
            src=root/'candidate'
            src.write_bytes(content)
            results[key]={}
            for role in ('public','terminal','heldout'):
                r=g.grade(src,root/(role+key),role)
                want=None if key=='invalid' else int(key in ('shortest','alternative'))
                require(r['reward']==want and r['verification_complete']==(want is not None),'Bad control')
                results[key][role]=r
    return dict(schema='phase-dual-witness-v1',producer=sha(__file__),materials=info,
                shortest_prefix=g.length,shortest_pairs=len(pairs),results=results,
                model_starts=0,transfer='Equivalent observed checker only; no unseen fault claim.')


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--materials',action='store_true')
    args=p.parse_args()
    if args.materials:
        print(json.dumps(produce(args.folder)))
    else:
        dump(args.folder,controls())
