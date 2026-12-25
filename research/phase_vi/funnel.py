"""Summarize frozen discovery outputs, keeping rejected gates separate."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import json
from .pipeline import database, read, identity
from .assets import summary

def gates(u, root):
    c = Counter()
    fam = set()
    gatekeys = []
    for p in (u / root).glob('*/gate'):
        d = read(p)
        fam.add(d['parents'][0].get('family'))
        c[str(d.get('length', 'pass'))] += 1
        gatekeys.append((d['name'], identity(d)))
    return dict(gated=sum(c.values()), counts=c, families=len(fam), review=len(list((u / root).glob('*/review'))), root=identity(sorted(gatekeys)))

def collect(u):
    with database(u / 'inventory.db') as db:
        results = summary(db)
        results['contracts'] = db.execute('select count(distinct task),count(distinct contract),count(distinct lineage),count(*)-count(lineage) from session').fetchone()
    for name in ['allpairs', 'activities', 'stream/tasks', 'stress', 'storage', 'rebuild2', 'rebuild3']:
        results[name] = gates(u, name)
    q = Counter()
    for x in (u / 'tasks').glob('*/decision.json'):
        q[read(x.parent / 'job.json')['kind'] + '/' + read(x)['status']] += 1
    results['finite_gates'] = q
    for name in ['allclock', 'stream/clocked', 'analysis/finite', 'analysis/risks']:
        seq = 'clock' in name
        c = Counter()
        s = set()
        t = 0
        for f in (u / name).glob('results/*.json' if seq else '*.json'):
            r = read(f)
            c[r['status']] += 1
            if 'signature' in r:
                s.add(r['signature'])
            if 'behavior' in r:
                s.add(r['behavior'])
            t += sum((r.get(k, 0) for k in ['compile_s', 'simulation_s', 'seconds', 'time']))
        results[name] = dict(status=c, behavior_keys=len(s), recorded_seconds=round(t, 2))
    tools = database(u / 'tool1.db')
    results['screen'] = dict(tools.execute('select scope,count(*) from evidence group by scope'))
    for k in ('iv', 'vl'):
        data = [json.loads(r)[k] for r, in tools.execute("select result from evidence where scope='module'")]
        results[k] = dict(status=Counter((x['status'] for x in data)), seconds=round(sum((x['seconds'] for x in data)), 2))
    for name in ['rebuild2', 'rebuild3']:
        data = [r for p in (u / name).glob('*.json') for r in read(p)['rows']]
        results[name]['edits'] = dict(Counter((r['status'] for r in data)))
    return results
if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    args = cli.parse_args()
    print(json.dumps(collect(args.root), sort_keys=True, indent=2))
