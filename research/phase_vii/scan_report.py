"""Link every graded delivery to the new public grid without overriding the historical grade."""
import sys
from pathlib import Path
from collections import Counter,defaultdict
from research.phase_vi.pipeline import read, write, database
from research.phase_vi.assets import require
from .legal import effects, AXES


def summarize(db, root, factorial=True):
    docs = []
    groups = defaultdict(list)
    for task,h,y,key in db.execute("select task,sha,reward,id from session join revision using(id) "
                                  "where family='scan_shadow' and kind='submission' and reward is not null"):
        a = read(root/'measured'/task/h)
        require(a['sha']==h, 'Changed artifact')
        f = a.get('failed')
        row = dict(key=key,task=task,sha=h,reward=y,status=a['status'],failed=f)
        docs.append(row)
        if f is not None:
            groups[task,h].append(row)
    totals = Counter((x['status'],int(x['reward']),bool(x['failed'])) for x in docs)
    flips = Counter()
    distinct = Counter()
    contradictions = []
    for (task,h),rows in groups.items():
        case = rows[0]
        outcomes = {x['reward'] for x in rows}
        if len(outcomes)>1 or 1 in outcomes and case['failed']:
            contradictions.extend(x['key'] for x in rows)
        distinct['unique'] += 1
        if 0 in outcomes:
            distinct['negative'] += 1
            distinct['detected'] += bool(case['failed'])
            if not factorial:
                continue
            for k,items in effects(case['failed']).items():
                flips[k] += bool(items)
    return dict(by_trial=sorted([*k,v] for k,v in totals.items()), counts=distinct, flips=flips,
                suspect=contradictions), docs


if __name__=='__main__':
    with database(Path(sys.argv[1])) as db:
        stat,rows = summarize(db,Path(sys.argv[2]),'--serial' not in sys.argv)
        write(Path(sys.argv[2])/'index.json',rows)
        write(Path(sys.argv[2])/'summary.json',stat)
        print(str(stat)[:620])
