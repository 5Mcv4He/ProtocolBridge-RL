"""Read-only evaluation report. No training-side selection, eligibility or ranking."""
import argparse
from collections import Counter,defaultdict

from research.cross_model_checkpoint import HOME,campaign,read,sha,require,dump,verify

ROOT=HOME/'paired-study'
# Only these task definitions explicitly evaluate an additional mutant separately.
EXTRA={'task_families.diagnostics_v2.pool','task_families.diagnostics_v3.pool',
       'task_families.probe_reduction_v1.task'}


def interpretation(entry):
    if entry['runtime'] in EXTRA and entry['goal'] in ('detect','isolate'):
        return 'extra_fault_detection'
    return 'other_task_specific_evaluation'


def label(value):
    if value is None:
        return 'null'
    require(type(value) in (int,float) and value in (0,1),'Invalid binary verdict')
    return 'pass' if value else 'fail'


def compare(result,held):
    require(result['trial']==held['trial'] and result['submitted'] and result['source']
            and result['source']==held['source'],'Evaluation is not on the submission')
    return label(result['reward'])+'/'+label(held['reward'])


def report(n):
    inventory=verify(ROOT,n)
    entries,matrix=campaign.inventory(HOME/'registry')
    groups=defaultdict(Counter)
    files=defaultdict(set)
    paired=defaultdict(dict)
    missing=Counter()
    rows=[]
    for slot in matrix[:n]:
        trial=slot['trial']
        entry=entries[slot['condition']]
        result=inventory['results'][trial]
        if not result['submitted']:
            missing[result['category']]+=1
            continue
        f=ROOT/'evaluation'/(trial+'.json')
        ev=read(f)
        pair=compare(result,ev)
        scope=interpretation(entry)
        groups[scope][pair]+=1
        files[scope].add(result['source'])
        paired[(slot['condition'],slot['repeat'])][slot['provider']]=label(ev['reward'])
        rows.append(dict(trial=trial,base=entry['base'],family=entry['family'],goal=entry['goal'],
                         runtime=entry['runtime'],scope=scope,outcome=pair,
                         source=ev['source'],evaluation=sha(f)))
    both=defaultdict(Counter)
    for (condition,_),results in paired.items():
        if set(results)=={'qwen','deepseek'}:
            both[interpretation(entries[condition])][results['deepseek']+'/'+results['qwen']]+=1
    require(len(rows)+sum(missing.values())==n,'Missing disposition')
    return dict(schema='independent-outcomes-v1',checkpoint=sha(ROOT/f'manifest-{n:04d}.json'),
                order='terminal / separate evaluation',model_order='deepseek / qwen',
                purpose='Evaluation only. Different objectives can disagree on a correct artifact.',
                missing=missing,by_objective=groups,paired_evaluation=both,
                distinct_files={k:len(v) for k,v in files.items()},rows=rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n',type=int)
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    data=report(args.n)
    dest=ROOT/'evaluation'/f'comparison-{args.n:04d}.json'
    if args.write:
        dump(dest,data)
    require(data==read(dest),'Different secondary outcomes')
    print(dict(data['by_objective']),data['missing'])
