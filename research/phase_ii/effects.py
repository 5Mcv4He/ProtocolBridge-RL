"""Analyze sealed cohorts separately. Condition and lineage sensitivity, no held-out outcomes."""
import argparse
from collections import Counter
import json

from . import study
from .report import buckets,load,require
from .capabilities import outcomes


def summarize(rows):
    result=outcomes(rows)
    for name in ('requests','actions','tests','post_fail_retest','regression_observed','no_change',
                 'returns','rejected','denied_tests','grade_seconds','service_seconds'):
        result[name]=sum(x[name] for x in rows)
    result['grade_by_role']={k:sum(r['role_seconds'][k] for r in rows)
                             for k in ('public','terminal','heldout')}
    result['public_grades']=sum(x['public_grades'] for x in rows)
    result['pre_grade_interruptions']=sum(x['pre_grade_interruptions'] for x in rows)
    result.update(stops=dict(Counter(x['stop'] for x in rows)),
                  first=dict(Counter(x['first'] for x in rows)),
                  cap=sum(r['tests']==r['limits']['tests'] for r in rows),
                  untested_at_cap=sum(r['submitted_untested'] and r['tests']==r['limits']['tests']
                                      for r in rows),
                  tested_final_pass=sum(r['reward']==1 and r['tested_after_change'] and r['public_binary']
                                        for r in rows))
    for key in ('repairs','successes','binary'):
        result['tokens_per_'+key]=result['tokens']/result[key] if result[key] else None
    return result


def sensitivity(rows):
    """Range of leave-one-whole-source-group-out effects. Not a confidence interval."""
    groups=buckets(rows,'group')
    if len(groups)<2:
        return None
    estimates=[study.paired([x for x in rows if x['group']!=k]) for k in groups]
    return {metric:{factor:[min(v[metric][factor] for v in estimates),
                            max(v[metric][factor] for v in estimates)] for factor in record}
            for metric,record in estimates[0].items()}


def analyze(cohort):
    rows=study.review(study.ROOT/cohort)
    if cohort=='spool':
        groups={x['task']:'uart_spool' for x in rows}
    else:
        groups={x['task']:x['keep_together'] for x in load()[0]}
    for r in rows:
        r['group']=groups[r['task']]
    require(len({r['limits']['tests']-(2 if r['arm'] in ('B','D') else 0)
                 for r in rows})==1,'Analyze distinct baseline budgets separately')
    return dict(group_count=len(buckets(rows,'group')),total=summarize(rows),
                arms={k:summarize(g) for k,g in sorted(buckets(rows,'arm').items())},
                by_task={k:summarize(g) for k,g in sorted(buckets(rows,'task').items())},
                effects=study.paired(rows),omit_group_range=sensitivity(rows))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cohort',choices=('block1','block2','pilot','spool','repeat'))
    print(json.dumps(analyze(parser.parse_args().cohort),indent=2))
