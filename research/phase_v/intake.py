"""Reconstruct the immutable requirement population before adding engineering observations."""
from argparse import ArgumentParser
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from research.phase_iv6 import matrix, scorecard
from research.phase_iv6.coverage import ROOT, digest, freeze, read, require

DATA = Path('experiments/phase-v')
ORIGINAL = '6d0b2220d8f538f6014846387a3c90baac02ce4d697735e0d16a222c42c3acf9'
BASE = '88ca4e34fd2843077c9e91717e08f7e90539b898'


def summarize(rows):
    """Describe start-level exposure and family sensitivity, not a population CI."""
    by_group = defaultdict(list)
    for x in rows:
        if x.get('joint') and x['reward'] in (0,1):
            by_group[x['joint']].append(x['reward'])
    means = [mean(g) for g in by_group.values()]
    return dict(groups_with_binary=len(means),
                binary_equal_group=mean(means) if means else None,
                omit_one_group_range=[(sum(means)-x)/(len(means)-1)
                                      for x in (max(means),min(means))] if len(means)>1 else None,
                artifacts=sorted({r['file'] for r in rows if r.get('file')}),
                runtimes=sorted({r['runtime'] for r in rows if r.get('runtime')}),
                industrial_links=sum(bool(r.get('industrial_jobs')) for r in rows),
                linked_submissions=sum(bool(r.get('submitted')) and any(
                    j['stage']!='live public' for j in r.get('industrial_jobs',[])) for r in rows))


def baseline(root):
    path = root/'audit/coverage/requirements.jsonl'
    require(digest(path)==ORIGINAL and digest(root/'ledger.jsonl')==scorecard.LEDGER,
            'Expected frozen IV.6 release')
    require(digest(ROOT/'current.jsonl')==digest(root/'audit/report.jsonl'), 'Changed report')
    report, = read(ROOT/'current.jsonl')
    require(json.loads(json.dumps(scorecard.build(root)))==next(read(ROOT/'scorecard.jsonl')),'Reconcile summary first')
    records = list(read(root/'ledger.jsonl'))
    actual = list(matrix.gaps(records,list(matrix.new_starts())))
    require(len(actual)==len({r['id'] for r in actual})==91 and actual==list(read(path)),
            'Coverage predicates drifted')
    flags = Counter(k for row in actual for k in row['gaps'])
    require(flags==report['coverage']['flags'],'Scope drift')
    active = matrix.current_configs(records)
    for req in actual:
        a = matrix.ALIASES.get(req['activity'],req['activity'])
        group = [x for x in records if x.get('family') in req['families']
                 and matrix.ALIASES.get(x.get('activity'),x.get('activity'))==a]
        current = [x for x in group if x.get('config') in active and
                   x['status'] not in ('paused','archived') and x.get('study_role')!='reserved']
        require(matrix.summarize(current)==req['current_entry_evidence'],'Inconsistent eligibility')
        yield dict(req,history_detail=summarize(group),current_detail=summarize(current),
                   baseline=BASE,ledger=scorecard.LEDGER,
                   work_items=[req['id']+'/'+k for k in req['gaps']])


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('release',type=Path)
    p.add_argument('output',type=Path)
    args = p.parse_args()
    cells = list(baseline(args.release))
    print(freeze(args.output,cells),Counter(k for x in cells for k in x['gaps']))
