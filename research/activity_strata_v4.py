"""Regroup the two activity studies by delivered condition, including the public feedback adapter."""
from collections import Counter, defaultdict
from hashlib import sha256
import json

from task_families.diagnostics_v3.pool import ROOT, require, sha, read, HOME as FIRST

NEXT = FIRST.parent/'activity-v4'


def digest(item):
    return sha256(json.dumps(item,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def binding(record, plan, item):
    cond = record['condition']
    require(record['condition_sha256']==digest(cond)
            and all(cond[k]==plan[k] for k in ('model','reasoning_effort','max_tests','max_actions',
                                               'max_output_tokens','max_requests'))
            and record['task_id']==cond['task']==item['task_id']
            and record['arm']==item['feedback'] and record['goal']==item['goal']
            and record['base_task_id']==item['base_task_id'] and record['trial_id']==item['trial_id'],
            'Inconsistent frozen condition')
    return dict(condition=digest(cond),timeout=plan['max_trial_seconds'],
                **{k:item.get(k) for k in ('base_task_id','task_id','goal','feedback','runner','initial_sha256',
                                            'spec_sha256','metadata_sha256','gate_sha256','start_condition')})


def count(rows):
    finals = Counter(r['reward'] for r in rows)
    require(set(finals)<={0,1,None} and all(type(r['reward']) is not bool for r in rows),'Unexpected reward')
    return dict(starts=len(rows),submitted=sum(r['submitted'] for r in rows),passed=finals[1],
                failed=finals[0],null=finals[None],binary=finals[0]+finals[1],
                different_successes=len({r['final'] for r in rows if r['reward']==1}),
                public_binary=sum(r['public_binary'] for r in rows),
                retested_repair=sum(r['strict'] for r in rows),tokens=sum(r['tokens'] for r in rows),
                trial_seconds=round(sum(r['seconds'] for r in rows),3),
                tests=sum(r['tests'] for r in rows),measured=sum(r['measured'] for r in rows),
                untested_submissions=sum(r['untested'] for r in rows))


def analyze():
    provenance = {}
    def load(f):
        provenance[str(f.relative_to(ROOT))] = sha(f)
        return read(f)
    lineage = load(NEXT/'lineage.json')
    decisions = load(NEXT/'public-decisions.json')
    lines = {r['trial']:r for r in lineage['rows']}
    public = {r['trial']:r for r in decisions['rows']}
    groups,old = defaultdict(list),defaultdict(set)
    labels = {}
    seen = set()
    for home in [FIRST,NEXT]:
        ledger = {r['trial']:r for r in load(home/'results/trials.json')['rows']}
        for f in sorted(home.glob('?/results.json')):
            plan = load(home/(f.parent.name+'-plan.json'))
            require(sha(f)==lineage['inputs'][str(f.relative_to(ROOT))],'Changed trial results')
            source = load(f)
            expected = {i['trial_id']:i for i in plan['episodes']}
            require(len(expected)==len(plan['episodes'])==len(source['rows']),'Missing episodes')
            for row in source['rows']:
                name = row['trial_id']
                key = binding(row,plan,expected[name])
                rec,trace,delivery = ledger[name],lines[name],public[name]
                require(name not in seen and key['condition']==trace['condition']
                        and key['initial_sha256']==trace['start']
                        and trace['reward']==rec['reward']==row['outcome']['reward']==delivery['terminal']
                        and trace['final']==rec['final']==row['final_sha256']
                        and trace['tokens']==rec['tokens']==row['resources']['tokens'],'Unmatched study')
                seen.add(name)
                h = digest(key)
                labels[h] = key
                old[key['condition']].add(h)
                groups[h].append(dict(id=name,block=trace['block'],reward=rec['reward'],final=rec['final'],
                                      submitted=rec['submitted'],strict='retested_repair' in trace['uses'],
                                      public_binary='excluded' not in trace['uses'],
                                      seconds=rec['seconds'],tokens=rec['tokens'],tests=rec['tests'],
                                      measured=rec['verified_tests'],untested=delivery['final_public']=='UNTESTED'))
    require(seen==lines.keys()==public.keys(),'Trial scope changed')
    result = {}
    for h,rows in groups.items():
        total = count(rows)
        result[h] = dict(key=labels[h],trials=[r['id'] for r in rows],counts=total,
                         blocks=sorted({r['block'] for r in rows}),
                         mixed=bool(total['passed'] and total['failed']))
    return dict(scope='Offline v3/v4, matched by recorded consumer and inputs, not identical model draws. '
                      'Selection arm and batch are recoverable from trial IDs. Null retained. '
                      'No held-out performance, estimates of future success or policy comparisons.',
                reviewer=sha(__file__),sources=provenance,original_keys=len(old),
                splits={h:sorted(t) for h,t in old.items() if len(t)>1},
                totals=count([r for rows in groups.values() for r in rows]),
                repeated=sum(len(rows)>=2 for rows in groups.values()),
                repeated_binary=sum(r['counts']['binary']>=2 for r in result.values()),
                mixed=[h for h,v in result.items() if v['mixed']],groups=result)


if __name__=='__main__':
    print(json.dumps(analyze(),indent=2))
