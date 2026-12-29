"""Recompute evidence from raw, pinned solver answers or publish new immutable results."""
import argparse
import json
from pathlib import Path

from research.phase_vi.assets import require
from research.phase_vi.pipeline import read, write
from research.phase_vii.archive import save, load, seal
from research.phase_vii.generalization import review
from . import controls, field, industrial, mining, probes, receipts, recycle, stats, study
from .receipts import OUT
from . import protection, notation

PANELS = ('new', 'rare')


def policies(runs):
    """Two queries per policy, with the same initial model responses in both comparisons."""
    for prefix in PANELS:
        for length in (9,33):
            key = prefix+'a'
            yield from probes.audit(key, runs[key+'-712-base'], 'heuristic', length)
            for tag in ('a','b','c','patch','file'):
                key = prefix+tag
                for arm in study.STUDIES[key].arms:
                    yield from probes.audit(key, runs[key+'-'+arm], 'model', length)


def export(root, keys):
    for k in keys:
        if k in study.ALL:
            receipts.export(root, k)
        elif k == 'stopped':
            save(OUT/'stopped.ndjson.gz',receipts.stopped(root))
        elif k == 'protect':
            import gzip
            runs = list(map(json.loads,gzip.open(OUT/'field.ndjson.gz')))
            save(OUT/'protect.ndjson.gz', protection.audit(runs))
        elif k in ('decisions', 'checks'):
            import gzip
            jobs = {r['run']:r for block in study.STUDIES
                    for r in map(json.loads,gzip.open(OUT/(block+'.ndjson.gz')))}
            data = industrial.evidence(jobs) if k=='checks' else policies(jobs)
            save(OUT/(k+'.ndjson.gz'),data)
        else:
            raise ValueError('Unknown series')
        print('verified export', k, flush=True)


def contrasts():
    pairs = [
        ('first-unique','first-shared'), ('first-unique','second-varied'),
        ('second-logic','second-varied'), ('second-varied','rows-varied'),
        ('second-varied','third-mixed'), ('rows-varied','table-mixed'),
        ('context-unique','context-varied'), ('full-unique','full-varied')]
    for prefix in PANELS:
        pairs.extend((prefix+x,prefix+y) for x,y in (
            ('a-unique','a-shared'), ('a-unique','b-varied'), ('b-logic','b-varied'),
            ('b-varied','c-mixed'), ('b-varied','table-varied'), ('b-varied','natural-varied'),
            ('table-varied','mixrows-mixed'), ('natural-varied','mixwords-mixed'),
            ('patch-unique','patch-varied'), ('file-unique','file-varied'),
            ('patch-unique','file-unique'), ('patch-varied','file-varied')))
    return pairs


def historical(groups):
    info = field.audit()
    require(read(OUT/'field-plan.json') ==
            dict(rows=info,input=review.signature(study.material('field')[1]),
                 arms=list(study.ALL['field'].arms)), 'Historical test contamination')
    jobs = {k: v for k, v in groups.items() if k.startswith('field-')}
    def outcomes(arm):
        data = {}
        for job in jobs['field-'+arm]:
            for q,r in zip(info['rows'], job['grade']['rows'], strict=True):
                require(q['id']==r['id'] and q['starter']==r['starter'], 'Changed field stimulus')
                require(r['reward'] is not None,'Report shared denominators before quoting contrast')
                data[job['result']['plan']['seed'],q['id']] = r['strict']
        return data
    left, right = outcomes('unique'), outcomes('varied')
    paired = {}
    for role in ('bad', 'good'):
        keys = [(s,q) for s in (712,942) for q in info['rows'] if q['role']==role]
        paired[role] = dict(n=len(keys),**review.paired_difference(
            [dict(group=q['obj']) for s,q in keys],
            [left[s,q['id']] for s,q in keys], [right[s,q['id']] for s,q in keys]))
    return dict(sets={k:dict(field.summarize(v),cost=review.cost(v)) for k,v in jobs.items()},
                paired=paired)


def analyze(simulate=False, scan=False):
    data = read(OUT/'mining.json')
    if scan:
        require(mining.report()==data, 'Inventory changed')
    old = read(OUT/'recycle.json')
    require(len(list(recycle.questions(old))) == old['counts']['distinguished'], 'Witness mismatch')
    if simulate:
        require(recycle.report()==old, 'Historical pin replay drift')
    jobs, groups = receipts.collect(simulate)
    runs = {n:r for n,r in jobs.items() if n.split('-')[0] in study.STUDIES}
    primary = {k:v for k,v in groups.items() if not k.startswith('field-')}
    checks, = load('controls', OUT)
    if simulate:
        require(controls.evidence() == checks, 'Control mismatch')
    compiler, = load('compiler',OUT)
    guarded = list(load('protect',OUT))
    decisions = list(load('decisions', OUT))
    if simulate:
        require(list(policies(runs)) == decisions, 'Public decisions changed')
        require(compiler==notation.audit(), 'Specification compiler changed')
        require(guarded==list(protection.audit([v for k,v in jobs.items() if k.startswith('field-')])),
                'Changed fallback policy')
    probes.reconcile(decisions,runs)
    deltas=protection.reconcile(guarded,[v for k,v in jobs.items() if k.startswith('field-')])
    direct = list(jobs.values())
    summary = dict(combined=review.cost(direct), guarded_seconds=round(sum(j['duration'] for j in direct),3),
        interrupted=receipts.interruptions(jobs,load('stopped',OUT)),
        panels={panel:review.cost([job for name,job in jobs.items()
                if study.ALL[name.split('-')[0]].panel==panel])
                for panel in ('dev','reserve','exotic','field')},
        controls={k:len(v['rows'] if k=='witnesses' else v) for k,v in checks.items()},
        diagnostics=controls.diagnostics(),
        checks=industrial.review(runs, list(load('checks',OUT)), simulate),
        industrial=industrial.audit(runs, list(load('pins-vcs',OUT)), simulate),
        legacy_industrial=industrial.field_review([v for k,v in jobs.items() if k.startswith('field-')],
                                                  list(load('field-vcs',OUT)),simulate),
        public=probes.summarize(decisions), tool_pairs=probes.paired(decisions),
        guarded=protection.summarize(guarded), protection_delta=deltas, compiler=compiler,
        groups={k:stats.summarize(v) for k,v in primary.items()},
        runs={n:stats.inventory(r['grade']['rows']) for n,r in runs.items()},
        contrasts={x+' to '+y:stats.contrast(primary[x],primary[y]) for x,y in contrasts()},
        history=historical(groups), recycle={k:v for k,v in old.items() if k!='rows'})
    require(sum(r['strict'] for group in summary['groups'].values()
                for r in [group['total']]) == summary['checks']['uses'], 'Missing pass checks')
    return json.loads(json.dumps(summary, allow_nan=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export',type=Path,help='Local completed receipts directory')
    p.add_argument('--series',nargs='+')
    p.add_argument('--seal',action='store_true')
    p.add_argument('--publish',action='store_true')
    p.add_argument('--simulate',action='store_true',help='Regenerate RTL checks with Icarus and Yosys')
    p.add_argument('--scan',action='store_true',help='Rebuild the full historical RTL inventory')
    args = p.parse_args()
    if args.export:
        export(args.export, args.series or list(study.ALL))
        return
    if args.seal:
        seal(OUT)
    result = analyze(args.simulate,args.scan)
    if args.publish:
        write(OUT/'summary.json', result)
    require(result==read(OUT/'summary.json'), 'Publication mismatch')
    print(json.dumps({k:result[k] for k in ('combined','interrupted','checks','industrial')},
                     ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
