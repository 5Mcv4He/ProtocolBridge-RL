"""Build the portable study after exact replays, quarantine and lineage checks."""
import argparse
from collections import Counter
import json
from pathlib import Path

from research.phase_iii import lineage
from . import budget,reader,sources,suite
from .reader import require,digest


def configuration(slot,file):
    return suite.v.api.digest(dict(contract=slot['task'],spec=slot['spec'],initial=slot['initial'],
                                   file=file,verifier=slot['verifier'],limits=slot['limits'],
                                   feedback=slot['feedback']))


def observations(cohorts):
    from . import boundary_audit
    contrary = set(boundary_audit.audit(budget.v.read(budget.ROOT/'display-review.json')).values())
    for cohort in cohorts:
        for row,d in budget.records(cohort):
            slot = d['slot']
            if row['source'] in contrary:
                row = dict(row,candidate=False,exclude=row['exclude']+['line_width_counterexample'],
                           usage=['interaction','historical_score_rejected'])
            yield dict(row,parent=slot.get('parent_trial'),config=configuration(slot,row['file'])),d


def joined(records):
    for row,d in records:
        parent = [row['parent']] if row['parent'] else []
        yield row,dict(row,trace=d['trace'],submission=d.get('submission')),'iv',d['initial'],set(parent)


def build(dest,base,previous,cohorts):
    require(not dest.exists(),'Use a fresh export directory')
    records = list(observations(cohorts))
    old = list(lineage.records(base,previous,sources.PIN))
    require(len(old)==2610,'Earlier packages incomplete')
    origins,items = lineage.reconcile(old+list(joined(records)))
    data = []
    rows = []
    for row,d in records:
        key = row['trial']
        r = dict(row,keep_together=items[key]['joint'])
        rows.append(r)
        data.append(json.dumps(dict(evaluation=r,record=d),ensure_ascii=False,
                               separators=(',',':'),sort_keys=True)+'\n')
    dest.mkdir()
    raw = ''.join(data).encode()
    (dest/'study.jsonl').write_bytes(raw)
    summary = reader.legacy.summary(rows)
    manifest = dict(review=budget.v.sha(budget.ROOT/'display-review.json'),
                    challenges=budget.v.sha(budget.ROOT/'alternate-edges.json'),schema='engineering-observations-4',summary=summary,table=digest(raw),
                    cohorts=Counter(r['cohort'] for r in rows),prior=[lineage.PRIOR,sources.PIN],
                    lineage={k:origins[k] for k in ('sessions','groups_before','groups_after','largest')},
                    evidence={c:budget.v.sha(budget.ROOT/(c+'.json')) for c in cohorts})
    if 'page-path' in cohorts:
        manifest['path_review'] = budget.v.sha(budget.ROOT/'page-feedback.jsonl')
    for name,module in [('reader.py',reader),('legacy.py',reader.legacy)]:
        text = Path(module.__file__).read_bytes()
        (dest/name).write_bytes(text)
        manifest[name] = digest(text)
    blob = (json.dumps(manifest,sort_keys=True,indent=2)+'\n').encode()
    (dest/'manifest.json').write_bytes(blob)
    require(reader.load(dest,digest(blob))==[(r,d) for r,(_,d) in zip(rows,records,strict=True)],
            'Independent reading drift')
    return digest(blob),manifest


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dest',type=Path)
    cli.add_argument('phase_ii',type=Path)
    cli.add_argument('phase_iii',type=Path)
    cli.add_argument('cohort',nargs='+',choices=suite.PROFILES+suite.EXTENSIONS+('router-design',))
    args = cli.parse_args()
    print(json.dumps(build(args.dest,args.phase_ii,args.phase_iii,args.cohort),indent=2))
