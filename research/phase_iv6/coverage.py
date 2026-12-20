"""Original denominators and auditable, outcome-independent repeat allocation."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from research.phase_iv import suite, delivery
from research.phase_iv.audio_suite import require

BASE = 'eba5f2150d40003b6ef4123a7e1a9d35eb5d6b98'
ROOT = Path('experiments/phase-iv6')


def read(path):
    with Path(path).open() as stream:
        yield from map(json.loads, stream)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def freeze(path, data):
    """Never replace raw evidence or an existing release, even after interruption."""
    with path.open('x', encoding='utf8') as stream:
        for row in data:
            print(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(',', ':')), file=stream)
    return digest(path)


def catalog():
    # Load all 14 profiles before ordering by hash. The historical cache holds 11.
    profiles = {p:suite.index(p) for p in suite.CURRENT}
    cells = {}
    for profile,slots in profiles.items():
        family = suite.family(profile)
        file = suite.CAPABILITIES[family][2]
        for s in slots.values():
            k = delivery.configuration(s,file)
            cells.setdefault(k,dict(config=k,profile=profile,slot=s))
    require(len(cells)==1471, 'Unexpected historical scope')
    return cells


def snapshot(records, cells):
    require(len(records)==len({r['trial'] for r in records})==8390, 'History missing or repeated')
    groups = defaultdict(list)
    for r in records:
        if r.get('config') in cells:
            k = r['config']
            require(r['model']=='deepseek-flash' and r['status'] in ('current','followup')
                    and all(r[n]==cells[k]['slot'][n] for n in
                            ('task','spec','initial','verifier','feedback','limits')), 'Identity drift')
            groups[k].append(r)
    require(Counter(map(len,groups.values()))=={1:1271,2:142,3:10,5:44,6:4},'Baseline changed')
    held = {r.get('joint') for r in records if r.get('study_role')=='reserved'}
    rows = []
    for k,x in sorted(cells.items()):
        g = groups[k]
        r = g[0]
        require(len({z['joint'] for z in g})==1 and r['joint'], 'Ambiguous lineage')
        valid = sum(z['reviewed'] for z in g)
        rows.append(dict(config=k,profile=x['profile'],prior=x['slot']['trial'],
                         task=r['task'],origin=x['slot']['origin'],family=r['family'],
                         joint=r['joint'],reserve_overlap=r['joint'] in held,
                         history=sorted(z['trial'] for z in g),starts=len(g),reviewed=valid,
                         binary=sum(z['reward'] in (0,1) for z in g),
                         mean_tokens=round(sum(z['tokens'] for z in g)/len(g)),
                         add=max(0,3-valid)))
    return rows


def order(rows):
    """First repeat all singletons. Interleave profiles in each pass."""
    for wave in range(1,1+max(r['add'] for r in rows)):
        queues = defaultdict(list)
        for r in rows:
            if r['add']>=wave:
                queues[r['profile']].append(r)
        for g in queues.values():
            g.sort(key=lambda r:(r['reviewed'],sha256(f"{wave}/{r['config']}".encode()).digest()))
        for i in range(max(map(len,queues.values()))):
            for p,g in sorted(queues.items()):
                if i<len(g):
                    r = g[i]
                    yield dict(config=r['config'],profile=p,wave=wave,forecast=r['mean_tokens'],
                               trial=f"iv6-{wave}-{r['prior']}")


def capacity(records):
    cells = defaultdict(list)
    for r in records:
        if r['phase']=='IV.5' and r['cohort']=='capacity':
            cells[r['limits']['actions'], r['limits']['tests']].append(r)
    result = []
    for (actions,tests),g in sorted(cells.items()):
        submitted = sum(r['submitted'] for r in g)
        success = sum(r['reward']==1 for r in g)
        binary = sum(r['reward'] in (0,1) for r in g)
        require(all(r['submitted'] or r['reward'] is None for r in g),'Reward without submission')
        result.append(dict(actions=actions,tests=tests,starts=len(g),submitted=submitted,
                           binary=binary,success=success,failed=binary-success,
                           invalid=submitted-binary,unsubmitted=len(g)-submitted,
                           untested=sum(r['untested'] for r in g)))
    return result
