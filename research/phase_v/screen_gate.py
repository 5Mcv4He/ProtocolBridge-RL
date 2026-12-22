"""Cross-check shortest tests by partitions of output histories and by RTL."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import freeze, require, read
from task_families.sample_history.fixture import Grade, bench, design, simulate


def counts(d, goal, depth):
    """Independent exact-length DP, no BFS merging across lengths or pair bitmasks."""
    paths = Counter({((None,)*4,(0,)*4):1})
    answer = []
    for _ in range(depth):
        nxt = Counter()
        for (states, classes), n in paths.items():
            for word in design.WORDS[d]:
                after, pins = zip(*(design.fault(d,i,s,word) for i,s in enumerate(states)))
                if d==design.timebase and goal=='screen':
                    pins = [y[:2] for y in pins]
                marked = list(zip(classes,pins,strict=True))
                partition = tuple(marked.index(x) for x in marked)
                if goal=='diagnose' or partition[0]==partition[1]:
                    nxt[after,partition] += n
        paths = nxt
        answer.append(sum(n for (_,p),n in paths.items() if
                          (len(set(p))==4 if goal=='diagnose' else p[0] not in p[2:])))
    return answer


def witnesses(d, i):
    paths, queue = {None:()}, [None]
    for s in queue:
        for word,row in enumerate(design.WORDS[d]):
            after, _ = design.fault(d,i,s,row)
            path = paths[s]+(word,)
            if after not in paths:
                paths[after] = path
                queue.append(after)
            yield path


def examples():
    for job in design.objects():
        d = job.device
        first,n,visited = design.shortest(d,job.goal)
        require(counts(d,job.goal,len(first))==[0]*(len(first)-1)+[n],'Wrong minimum or count')
        traces = sorted({p for i in range(4) for p in witnesses(d,i)})
        mat, src = bench(job,[*traces,first])
        info = dict(task=job.name,control='detection',spec=fingerprint(job.spec()),
                    bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),source=fingerprint(src),
                    length=mat[2],minimum=len(first),solutions=n,nodes=visited,
                    witnesses=len(traces),expect=dict(status='pass',observations=mat[2]))
        yield info,mat,src


def verify(info,result):
    require(observation(result)==info['expect'], 'Simulation or oracle mismatch')


def controls(prefix):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'stimulus.json'
        for job in design.objects():
            d, goal = job.device, job.goal
            words = design.shortest(d,goal)[0]
            diff = design.differences(d,goal,words)
            wrong = list(diff)
            wrong[0] = int(not wrong[0])
            for label,data,reward in (
                ('minimum',[words,diff],1), ('mislabel',[words,wrong],0),
                ('short',[words[:-1],design.differences(d,goal,words[:-1])],0),
                ('initial',json.loads(job.source('draft')),0),
                ('type',[[True],diff],None), ('length',[words+(0,),diff],None)):
                path.write_text(json.dumps(data)+'\n')
                result = Grade(job,prefix).evaluate(path,'terminal')
                require(result['reward']==reward, 'Control failed')
                if reward is not None:
                    require(result['coverage']==dict(predicted=label!='mislabel',
                            separated=label in ('minimum','mislabel')),'Wrong rejection')
                yield dict(task=job.name,control=label,reward=reward,
                           source=result['source_sha256'],category=result['category'])


def audit(opened,industrial,prefix=None,replay=False):
    for (info,mat,src),a,b in zip(examples(),read(opened),read(industrial),strict=True):
        for row in (a,b):
            require(info.items()<=row.items(), 'Probe identity mismatch')
            verify(info,row)
        require(all(b[k+'_exit']==0 and b[k+'_seconds']>0 and len(b[k+'_sha256'])==64
                    for k in ('compile','run')), 'Industrial evidence incomplete')
        if replay:
            simulate(mat,src,prefix)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out', type=Path)
    cli.add_argument('--prefix', required=True,type=Path)
    a = cli.parse_args()
    a.out.mkdir(parents=True)
    print(freeze(a.out/'open.jsonl',(dict(i,**simulate(mat,src,a.prefix)) for i,mat,src in examples())))
    print(freeze(a.out/'controls.jsonl',controls(a.prefix)))
