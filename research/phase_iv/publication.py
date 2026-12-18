"""Reconcile the portable inventory with every sealed batch, including unstarted slots."""
import argparse
import json
from pathlib import Path

from . import budget, scorecard
from .reader import require

COHORTS = (
    'stereo-budget','scan-budget','pixel-budget','page-budget','pin-budget',
    'stereo-repair','scan-repair','pixel-repair','pin-scope','router-design',
    'burst-scope','stereo-local','scan-local','pixel-local','pixel-line','page-path','page-revised',
)
FIELDS = ('launches','reviewed','submitted','judged','accepted','failed','unjudged',
          'candidate','different_candidates','effective_repair','untested','requests',
          'tokens','cache','output','undiscounted_cny','scenario_cny','session_s','grade_s','model_wait_s')


def reconcile(totals):
    require(set(totals['cohort'])==set(COHORTS),'Incomplete cohort inventory')
    planned = unstarted = 0
    for name in COHORTS:
        meta = budget.v.read(budget.ROOT/(name+'.json'))
        actual = totals['cohort'][name]
        expected = len(meta['plan']['plan_order'])
        skipped = len(meta.get('curtailment',{}).get('unstarted',[]))
        cost = meta['cost']
        require(meta['records']==budget.v.sha(budget.ROOT/(name+'.jsonl')) and
                actual['launches']==expected-skipped and actual['requests']==meta['requests']
                and actual['tokens']==cost['tokens'] and
                round(actual['scenario_cny']*1e6)==cost['peak_estimate_micro_cny'] and
                round(actual['undiscounted_cny']*1e6)==cost['undiscounted_micro_cny'],
                'Receipt mismatch in '+name)
        planned += expected
        unstarted += skipped
    total = totals['all']
    require(total['launches']==planned-unstarted,'Slot mismatch')
    result = dict(manifest=totals['manifest'],planned=planned,unstarted=unstarted,all=total)
    for group in ('cohort','stage','engineering_source','activity'):
        parts = totals[group]
        for key in FIELDS:
            if key not in ('different_candidates','undiscounted_cny','scenario_cny','session_s','grade_s','model_wait_s'):
                require(total[key]==sum(p[key] for p in parts.values()),'Wrong '+group+' '+key)
        result[group] = {label:{key:r[key] for key in FIELDS} for label,r in parts.items()}
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('bundle',type=Path)
    cli.add_argument('--sha256',required=True)
    args = cli.parse_args()
    print(json.dumps(reconcile(scorecard.describe(args.bundle,args.sha256)),indent=2,sort_keys=True))
