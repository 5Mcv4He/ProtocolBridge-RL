"""Do deletions from a tested proposal still reach a globally sufficient minimum?"""
import argparse
from collections import Counter
from pathlib import Path

from research.cross_model_checkpoint import HOME,dump,read,sha
from research.cross_model_v1.transport import require
from task_families.probe_reduction_v1 import exhaust as ex, task
from scripts.exchange_reduction_v1 import deletion_only

PROOF=HOME/'paired-study/history-trim.json'


def frontier(capture,winning,seq):
    require(deletion_only(capture,seq),'Not a subsequence')
    size=min(m.bit_count() for m in winning)
    sizes=[mask.bit_count() for mask,s in ex.subsequences(capture) if mask in winning and deletion_only(seq,s)]
    return dict(can_delete_to_minimum=size in sizes,
                best_by_deletion=min(sizes,default=None),one_step=sum(v==len(seq)-1 for v in sizes))


def qualify(name):
    folder=Path('tasks')/name
    eid=read(folder/'task.json')['origin']
    record=read(ex.REPORT)['jobs'][eid]
    contract,_,_,_,source,rows=ex.parent(eid)
    c=contract['contract']
    legal=ex.LEGAL+ex.controls(c)
    wins=set()
    classes={}
    for mask,proposal in ex.subsequences(rows):
        outputs=[ex.predict(c,proposal,model) for model in legal]
        require(outputs[0]==outputs[1],'Nonmatching legal controls')
        classes[mask]=len(set(outputs))
        if classes[mask]==len(legal)-1:
            wins.add(mask)
    expected=ex.summarize(rows,[int(k in wins) for k in classes])
    require(expected.items()<=record.items() and record['compile_exit']==record['simulation_exit']==0
            and sha(source)==sha(folder/'workspace/tests.json'),'Different industrial enumeration')
    return rows,wins,classes


def assess(path,test,rows,wins,classes):
    require(sha(path)==test.get('source',test.get('candidate')),'Proposal mismatch')
    if test['reason']=='invalid':
        return dict(invalid=True)
    seq=read(path)
    matches=[classes[m] for m,s in ex.subsequences(rows) if s==seq]
    require(len(seq)==test['length'] and set(matches)=={test['distinct']},'Different number of readbacks')
    return frontier(rows,wins,seq)


def build(base):
    proof=read(PROOF)
    results={}
    for name,arms in proof['groups'].items():
        rows,wins,classes=qualify(name)
        for arm,r in arms.items():
            trial=r['trial']
            folder=base/trial.split('-')[1].upper()/'runs'/trial/'session'
            calls=[]
            for t in r['tests']:
                p=folder/('public-%02d'%t['step'])/'candidate.json'
                calls.append(assess(p,t,rows,wins,classes))
            final=assess(folder/'submission/tests.json',r['terminal'],rows,wins,classes)
            results[trial]=dict(task=name,arm=arm,public=calls,submitted=final)
    return dict(schema='deletion-reachability-v1',proof=sha(PROOF),industrial=sha(ex.REPORT),source=sha(Path(__file__)),
                counts=summarize(results),results=results)


def summarize(results):
    totals={}
    for trial,r in results.items():
        ct=totals.setdefault(r['arm'],Counter())
        ct['trials']+=1
        for key,val in [('public',x) for x in r['public']]+[('submitted',r['submitted'])]:
            label='invalid' if val.get('invalid') else 'retained' if val['can_delete_to_minimum'] else 'lost'
            ct[key+'_'+label]+=1
    return totals


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    path=PROOF.with_name('trim-paths.json')
    if args.archive:
        dump(path,build(args.archive))
    report=read(path)
    require(report['proof']==sha(PROOF) and report['industrial']==sha(ex.REPORT)
            and report['source']==sha(Path(__file__)) and summarize(report['results'])==report['counts'],
            'Inconsistent path analysis')
    print(report['counts'])
