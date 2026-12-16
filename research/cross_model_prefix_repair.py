"""Repair paired monitor witnesses from real failed submissions, preserving sample roles."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research import cross_model_witness as witness
from research.bridge_phase.checker import check_path, independent, expected, WORDS
from research.cross_model_v1.episode import read, sha, save
from research.cross_model_v1.transport import require

ROOT = witness.ROOT
OUT = ROOT/'prefix-repair.json'
PARENTS = ('deepseek', 'qwen')


def parent(service):
    require(service in PARENTS, 'Unknown origin')
    key = service+'-isolate-witness'
    path = ROOT/'validation/training'/(key+'.json')
    row = read(path)
    info = witness.exchange.analyze(row)
    require(info['trial']==key and info['reward']==0 and info['submitted']
            and info['provider']==service and row['task']==witness.TASK, 'Wrong failed trial')
    initial = row['submission'].encode()
    require(sha256(initial).hexdigest()==row['audit']['source'], 'Wrong submission')
    return row, initial, sha(path)


def locations(row, base):
    history = []
    monitor = json.loads(base.sources[0])
    for entry in row['trace']:
        if not entry['executed'] or entry['action']['tool']!='edit':
            continue
        raw = entry['action']['content'].encode()
        h = sha256(raw).hexdigest()
        require(entry['observation']['source_sha256']==h, 'Changed edit')
        p, _, _ = witness.parse(raw)
        contract = independent(p)
        actual = check_path(base.tables[0], p)
        require(actual==witness.direct(monitor, p), 'Different monitor interpretation')
        history.append(dict(action=entry['action_index'], source=h, length=len(p),
                            contract_stop=contract, monitor_stop=actual))
    require(history[-1]['source']==row['audit']['source'], 'Different final artifact')
    return history


def distance(start, target):
    p, a, b = start
    # Removing whole prefix samples is free. No reordering, no swaps of the suffix roles.
    return min(sum(x!=y for x,y in zip(z+a+b, ''.join(target))) for z in p)


def independent_solutions(source):
    """Scan transitions directly, without the compiled state table or event ledger."""
    monitor = json.loads(source)
    def endings(path, phase):
        false, missed = [], []
        for w in WORDS:
            legal = expected(phase,w)!='!'
            rejected = witness.direct(monitor, path+[w]) is not None
            if legal and rejected:
                false.append(w)
            if not legal and not rejected:
                missed.append(w)
        return {(a,b) for a in false for b in missed}
    require(not endings([], 'idle'), 'Empty prefix suffices')
    found = set()
    for first in WORDS:
        phase = expected('idle',first)
        if phase!='!' and witness.direct(monitor,[first]) is None:
            found.update((first,a,b) for a,b in endings([first],phase))
    return found


class Grader:
    def __init__(self, service):
        self.base = witness.Grader()
        row, self.raw, self.projection = parent(service)
        self.history = locations(row,self.base)
        self.start = witness.parse(self.raw)
        require(self.start[0] and self.base.length==1
                and independent_solutions(self.base.sources[1])==self.base.solutions,
                'No independently confirmed short pair')
        self.cost = {s:distance(self.start,s) for s in self.base.solutions}
        self.limit = min(self.cost.values())
        require(0<self.limit<max(self.cost.values()), 'No meaningful edit bound')

    def grade(self, src, out, role):
        with TemporaryDirectory() as tmp:
            result = self.base.grade(src, Path(tmp)/'pair', role)
        if result['verification_complete']:
            p, a, b = witness.parse(src.read_bytes())
            if len(p)==1:
                key = (p[0],a,b)
                if role=='public':
                    used = distance(self.start,key)
                else:
                    words = self.start
                    used = min((int(z+words[1]+words[2],2)^int(''.join(key),2)).bit_count()
                               for z in words[0])
                    require((key in self.cost)==bool(result['reward']), 'Different witness')
                result['flips'] = used
                if result['reward'] and used>self.limit:
                    result.update(reward=0, category='insufficient_detection')
        require(sha(src)==result['source_sha256'], 'Changed probe')
        out.mkdir()
        save(out/'result.json',result)
        return result


def produce(service, folder):
    g = Grader(service)
    folder.mkdir(parents=True)
    (folder/'witness.json').write_bytes(g.raw)
    instruction = f"""
The initial pair is faulty. Keep exactly one of its prefix samples, deleting the others.
Then flip at most {g.limit} individual bits in total across that retained sample and the two
last samples. Count differing positions within the same role. Any choice of retained
sample meeting the bound is accepted. Write the resulting pair in the format above.
"""
    (folder/'spec.md').write_bytes(witness.plan_payload(g.base.sources[0])+instruction.encode())
    return dict(task=dict(witness.TASK,task_id='phase_prefix_repair_'+service+'_v1'),
                inputs={p.name:sha(p) for p in folder.iterdir()},projection=g.projection)


def qualify():
    report = {}
    for service in PARENTS:
        g = Grader(service)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = produce(service,root/'starter')
            test = root/'witness.json'
            results = Counter()
            def run(raw, want, kind):
                test.write_bytes(raw)
                for role in ('public','terminal','heldout'):
                    record = g.grade(test,root/f'grade-{sum(results.values())}',role)
                    require(record['reward']==want, 'Different classification')
                    results[kind]+=1
            run(g.raw,0,'parent')
            run(b'{}',None,'invalid')
            for (p,a,b),cost in sorted(g.cost.items()):
                def pair(x,y):
                    return json.dumps(dict(prefix=[p],false_alarm=x,miss=y)).encode()
                run(pair(a,b),int(cost==g.limit),'minimal' if cost==g.limit else 'over_limit')
                run(pair(b,a),0,'reversed')
            report[service]=dict(data, edits=g.history,flips=g.limit,
                                 histogram=sorted([n,count] for n,count in Counter(g.cost.values()).items()),
                                 controls=results)
    return dict(implementation=sha(__file__), schema='monitor-prefix-repair-v1',
                parents=report, model_starts=0)


if __name__=='__main__':
    import sys
    verified = qualify()
    if '--write' in sys.argv:
        witness.dump(OUT,verified)
    require(verified==read(OUT), 'Different controls')
    print({s:p['controls'] for s,p in verified['parents'].items()})
