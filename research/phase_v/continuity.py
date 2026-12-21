"""Independent follow-up to a missing public tool receipt. Never replace a panel cell."""
from research.phase_iv6.coverage import require
from . import benchmark, suite

NAME = 'continuity-vstd'
OUTAGES = ('vstd-4-v-6a84431f05de3b',)


def enroll(official):
    stopped = {r['trial']:r for r in official if r['interrupted']}
    require(set(stopped)==set(OUTAGES),'Check outage identities before enrollment')
    plan = {s['trial']:(i,s) for i,s in suite.schedule(suite.roster())}
    require(len(official)==len(plan) and {r['trial'] for r in official}==set(plan),
            'Incomplete panel')
    result = []
    for t in OUTAGES:
        row = stopped[t]
        item,slot = plan[t]
        require(row['stop']=='public_infrastructure' and row['reward'] is None and
                not row['submitted'] and row['config']==item['config'] and
                sum(r['reviewed'] for r in official if r['config']==row['config'])==4,
                'Missing confirmed dispatch outage')
        result.append((item,dict(slot,trial='continuity-'+t)))
    return result


def collect(folder,ref,official,seen,versions):
    require(ref['batch']==NAME,'Wrong follow-up')
    rows,total = benchmark.measure(folder,ref,enroll(official),seen,versions)
    for row,parent in zip(rows,OUTAGES,strict=True):
        original, = (r for r in official if r['trial']==parent)
        row.update(status='followup',study_role='repeat',role='benchmark',exclude=True,
                   parent_trial=parent,arm=row['treatment'],base=original['base'],method='open',
                   component=original['component'],industrial_jobs=[],industrial_evidence=[],cohort=NAME)
    return rows,total
