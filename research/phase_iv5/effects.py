"""Block-level effects, all starts as denominator. Interruption never counts as delivery."""
from collections import Counter
from math import comb
from statistics import mean
from . import report,study,consumer
from .matched import require,v


def contrast(name,items=None):
    if items is None:
        items = consumer.read(name,set())
    metrics = ('success','submitted','untested','repair','tokens')
    data = []
    for r,d in items:
        s = d['slot']
        arm = dict(workspace=s['limits']['status'],reserve=s['limits']['status'],
                   repeat=s['limits']['tests']==4,missing=s.get('test_policy')=='half',
                   trim=s.get('policy')=='fault_map',sweep=s.get('policy')=='event',
                   progress=s.get('policy')=='counts')[name]
        # The historical null follow-up includes different original budgets on the same start.
        block = s.get('reference',s['condition'])
        data.append(dict(r,arm=int(arm),block=block,version=s['initial'],
                         verifier=s['verifier'],spec=s['spec'],feedback=s['feedback']))
    blocks = report.strata(data,['family','task','block'])
    effects = {}
    paired = Counter()
    for (family,task,b),g in blocks.items():
        for field in ('version','verifier','spec','feedback'):
            require(len({z[field] for z in g})==1,'Mismatched '+field)
        arms = report.strata(g,['arm'])
        require(set(arms)=={(0,),(1,)} and len(arms[0,])==len(arms[1,]),'Incomplete pair')
        x,y = [study.describe(arms[j,]) for j in range(2)]
        paired['same' if x['success']==y['success'] else
               'improved' if x['success']<y['success'] else 'worse'] += 1
        effects[b] = dict(family=family,task=task,
                          **{m:(y[m]-x[m])/x['records'] for m in metrics})
    require(len(effects)==len(blocks),'Repeated condition key')
    estimates = {}
    for m in metrics:
        groups = report.strata(effects.values(),['family'])
        families = {k[0]:mean(mean(z[m] for z in h) for h in report.strata(g,['task']).values())
                    for k,g in groups.items()}
        loo = [mean(y for j,y in families.items() if j!=k) for k in families] if len(groups)>1 else []
        estimates[m] = dict(by_family=families,equal_weight=mean(families.values()),
                            leave_one_out=[min(loo),max(loo)] if loo else None)
        if len(groups)==1:
            tasks = [mean(z[m] for z in g)
                     for g in report.strata(effects.values(),['task']).values()]
            if len(tasks)>1:
                leave = [(sum(tasks)-z)/(len(tasks)-1) for z in tasks]
                estimates[m]['leave_one_task_out'] = [min(leave),max(leave)]
    return dict(blocks=len(blocks),direction=paired,
                arms={k[0]:study.describe(g) for k,g in report.strata(data,['arm']).items()},
                effects=estimates)


def repeatability(rows):
    values = {}
    for (name,),g in report.strata(rows,['cohort']).items():
        if name in ('pilot','controller','missing'):
            continue
        groups = report.strata(g,['config','model'])
        table = Counter()
        result = {}
        for z in groups.values():
            c = report.counts(z)
            k = 'mixed' if c['success'] and c['failed'] else (
                'only_null' if c['null']==len(z) else 'all_success' if c['success']==len(z)
                else 'all_failure' if c['failed']==len(z) else 'partial')
            table[k] += 1
        for k in (1,2,3,4,5,10):
            eligible = [z for z in groups.values() if len(z)>=k]
            if eligible:
                scores = [1-comb(len(z)-sum(x['reward']==1 for x in z),k)/comb(len(z),k)
                          for z in eligible]
                result[k] = dict(configurations=len(scores),mean=mean(scores))
        values[name] = dict(states=table,pass_at=result)
    return values


def revisit(rows):
    prior = {r['trial']:r for r in rows if r['phase'] in ('IV','IV-extra')}
    fresh = [r for r in rows if r['phase']=='IV.5' and r['cohort']=='repeat']
    output = []
    for (key,),g in report.strata(fresh,['config']).items():
        old = [r for r in prior.values() if r.get('config')==key and r['status']=='current']
        require(old and len(g)==4,'Missing paired history')
        output.append(dict(config=key,family=g[0]['family'],task=g[0]['task'],prior=report.counts(old),
                           fresh=report.counts(g),tests=g[0]['limits']['tests']))
    return output


if __name__=='__main__':
    import sys,json
    for name in sys.argv[1:]:
        print(json.dumps({name:contrast(name)}))


def prompt_receipts(d):
    """Validate state against visible revision history, not the terminal outcome."""
    from .matched import fingerprint
    s = d['slot']
    tested = set()
    version = s['initial']
    checks = 0
    delivered = 0
    counters = s['policy'] in ('remaining','both')
    flag = s['policy'] in ('checked','both')
    for index,e in enumerate(d['trace'],1):
        z,a = e['observation'],e['action']
        require(index==e['action_index'],'Action order changed')
        if e['executed'] and a['tool']=='edit':
            version = fingerprint(a['content'])
        if e['executed'] and a['tool']=='test':
            require(z['source_sha256']==version,'Unbound check')
            checks += 1
            tested.add(version)
        require(('actions_left' in z)==('tests_left' in z)==counters
                and ('current_public_tested' in z)==flag,'Condition crossover')
        if counters:
            require(z['actions_left']==s['limits']['actions']-index
                    and z['tests_left']==s['limits']['tests']-checks,'Counter drift')
        if flag:
            require(z['current_public_tested'] is (version in tested),'Wrong revision')
        delivered += e['observation_delivered']
    return delivered


def indicators(items):
    """Two intervention bits. Every selected initial state contributes one block."""
    from .brief import POLICIES
    rows = []
    for r,d in items:
        slot = d['slot']
        rows.append(dict(r,policy=slot['policy'],task=slot['condition'],delivered=prompt_receipts(d),
                         key=(slot['spec'],slot['initial'],slot['verifier'],slot['feedback'],
                              v.api.digest(slot['limits']))))
    groups = report.strata(rows,['task'])
    require(len(groups)==20 and all(Counter(z['policy'] for z in g)==Counter(POLICIES*3)
                and len({z['key'] for z in g})==1 for g in groups.values()),
            'Incomplete policy comparison')
    require(Counter(g[0]['family'] for g in groups.values()).most_common()[0][1]==4
            and len(set(r['family'] for r in rows))==5,'Task mix changed')
    return dict(blocks=len(groups),
                delivered={k[0]:sum(x['delivered'] for x in g)
                           for k,g in report.strata(rows,['policy']).items()},
                arms={k[0]:study.describe(g) for k,g in report.strata(rows,['policy']).items()},
                contrasts={name:study.difference(rows,'policy',dict(zip(POLICIES,weights,strict=True)))
                           for name,weights in [('counter',(-.5,.5,-.5,.5)),
                                                ('tested',(-.5,-.5,.5,.5)),
                                                ('interaction',(1,-1,-1,1))]})
