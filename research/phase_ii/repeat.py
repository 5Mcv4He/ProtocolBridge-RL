"""Adaptive replication on the four diagnosis tasks, preserving the initial crossover."""
from .design import blocks, SAMPLE
from .report import require, buckets


def assignment(history):
    keys=SAMPLE[:4]
    return [dict(slot,repeat=rep)
            for rep,seed in enumerate((31011,31021),1)
            for slot in blocks(history,keys,seed,f'repeat{rep}')]


def check(initial,follow):
    first=[dict(r,repeat=0) for r in initial if r['task'] in SAMPLE[:4]]
    combined=first+follow
    groups=buckets(combined,'task')
    require(set(groups)==set(SAMPLE[:4]) and
            len({z['trial'] for z in combined})==len(combined)==48,'Missing block')
    cells=[]
    for key,task in groups.items():
        require(len({r['condition'] for r in task})==1,'Changed task')
        for label in 'ABCD':
            rows=sorted([r for r in task if r['arm']==label],key=lambda x:x['repeat'])
            require([x['repeat'] for x in rows]==[0,1,2] and
                    all(z['limits']==rows[0]['limits'] for z in rows),'Cell drift')
            cells.append(dict(task=key,arm=label,trial=[r['trial'] for r in rows],
                              outcomes=[r['reward'] for r in rows],
                              submissions=sum(r['submitted'] for r in rows),
                              untested=sum(r['submitted_untested'] for r in rows),
                              repairs=sum(r['repair_opportunity_chain'] for r in rows),
                              tokens=sum(r['tokens'] for r in rows)))
    return cells


def analyze():
    from . import study
    from .effects import summarize
    initial=study.review(study.ROOT/'block1')
    follow=study.review(study.ROOT/'repeat')
    cells=check(initial,follow)
    return dict(cells=cells,follow=summarize(follow),effects=study.paired(follow),
                by_repeat={i:study.paired(group) for i,group in buckets(follow,'repeat').items()},
                variation=sum(0 in c['outcomes'] and 1 in c['outcomes'] for c in cells),
                null_present=sum(None in c['outcomes'] for c in cells))


if __name__=='__main__':
    import json
    print(json.dumps(analyze(),indent=2))
