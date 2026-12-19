"""Link industrial jobs to submissions, keeping controls and multiple roles separate."""
from collections import Counter,defaultdict
import json
from pathlib import Path
from . import consumer
from .matched import v,require

PANEL = {
    'submission-vcs':('VCS','submitted RTL','label'),
    'tail-vcs':('VCS','page negative challenges','task'),
    'code-coverage':('VCS','URG coverage','parent'),
    'bit-vcs':('VCS','bit sweep','task'),
    'tester':('TetraMAX','model patterns with trusted expected output','trial'),
    'timing-submissions':('DC+PT','applied delays','trial'),
    'guide-submissions':('DC+PT','applied delays','trial'),
    'terms-submissions':('DC+PT','applied delays','trial')}


def link(rows):
    trials = {r['trial']:r for r in rows}
    require(len(trials)==len(rows),'Repeated launch')
    jobs = defaultdict(list)
    for name,(tool,stage,key) in PANEL.items():
        for i,x in enumerate(v.read(consumer.ROOT/(name+'.json'))):
            if name in ('tail-vcs','bit-vcs') and not x['label'].startswith('actual'):
                continue
            if name=='code-coverage' and x['label']!='model':
                continue
            trial = x[key]
            r = trials.get(trial)
            require(r and r['submitted'] and r['source'] and
                    x.get('source',x.get('artifact'))==r['source'],'Unbound industrial file')
            require('reward' not in x or x['reward']==r['reward'],'Disputed applied input')
            jobs[trial].append(dict(tool=tool,stage=stage,file=name,index=i))
    linked = []
    for trial,items in sorted(jobs.items()):
        r = trials[trial]
        linked.append(dict(trial=trial,phase=r['phase'],task=r['task'],family=r['family'],
                           digest=r['source'],jobs=items))
    current = [z for z in linked if z['phase']=='IV.5']
    groups = defaultdict(Counter)
    for r in rows:
        if r['phase']=='IV.5':
            counts = groups[r['family']]
            counts['submitted'] += r['submitted']
            counts['sampled'] += r['trial'] in jobs
    return dict(observations=sum(map(len,jobs.values())),linked=linked,by_family=groups,
                current_submissions=len(current),distinct_files=len({r['digest'] for r in current}),
                current_tasks=len({r['task'] for r in current}))


if __name__=='__main__':
    import sys
    with Path(sys.argv[1]).open() as stream:
        print(json.dumps(link(list(map(json.loads,stream))),indent=2,sort_keys=True))
