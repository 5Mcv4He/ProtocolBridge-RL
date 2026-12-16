"""Per-entry coverage. No pilot, alias or historical attempt can fill a main slot."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

from research.cross_model_uses import HOME, pilot
from research.cross_model_v1.campaign import inventory,lines
from research.cross_model_v1.episode import read,sha
from research.cross_model_v1.pairs import collect
from research.cross_model_v1.transport import MODELS,require


def table(primary=None,checkpoint=None):
    registry=HOME/'registry'
    entries,matrix=inventory(registry)
    hist=read(HOME/'history-map.json')
    review=read(HOME/'binding-review.json')
    require(hist['registry']==review['index']==sha(registry/'index.json')
            and hist['origin']==sha(registry/'history.jsonl')
            and set(review['conditions'])=={s['condition'] for s in matrix},'Different scope')
    prior=defaultdict(list)
    for i,r in enumerate(lines(registry/'history.jsonl'),1):
        prior[r['task']].append((i,r))
    pilots=Counter(r['task'] for r in pilot()['rows'])
    slots=defaultdict(list)
    for s in matrix:
        slots[s['condition']].append(s)
    if checkpoint is None:
        records={} if primary is None else collect(registry,*primary)['results']
    else:
        from research.cross_model_checkpoint import verify
        require(primary is None,'Select either a frozen checkpoint or a live directory')
        records=verify(HOME/'paired-study',checkpoint)['results']
    output=[]
    for c,r in entries.items():
        key=r['task_id']
        history=prior[key]
        agg=dict(condition=c,base=r['base'],task=key,family=r['family'],goal=r['goal'],start=r['start'],
                 entry=r['kind'],public_tests=r['public_tests'],scope='bound' if c in review['conditions'] else 'alias',
                 historical_exact_id=len(history),historical_tool_traces=sum(v['trajectory'] for _,v in history),
                 same_spec_and_start=sum(v['spec']==r['spec'] and v['initial']==r['initial'] for _,v in history),
                 historic_hold_flags=sum(i in hist['quality_hold_lines'] for i,_ in history),
                 deepseek_pilot_exact_id=pilots[key])
        for provider in MODELS:
            counts=Counter()
            for s in slots[c]:
                if s['provider']!=provider:
                    continue
                result=records.get(s['trial'])
                if result is None:
                    counts['pending']+=1
                elif not result['reviewed'] and checkpoint is not None:
                    counts['interrupted']+=1
                    counts['tokens']+=result['usage']['tokens']
                elif not result['reviewed']:
                    counts['review']+=1
                else:
                    counts[{1:'pass',0:'fail',None:'null'}[result['reward']]]+=1
                    counts['tokens']+=result['reported_tokens']
                    counts['submitted']+=int(result['submitted'])
                    counts['public_retest_chains']+=int(result['verified_repair'])
            for field in ('pending','review','pass','fail','null','tokens','submitted','public_retest_chains'):
                agg[provider+'_'+field]=counts[field]
            if checkpoint is not None:
                agg[provider+'_interrupted']=counts['interrupted']
            require(counts['interrupted']+sum(counts[k] for k in ('pending','review','pass','fail','null'))==
                    (0 if r.get('alias') else 3),'Unreconciled condition')
        output.append(agg)
    return output


def write(path,rows):
    with path.open('x',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--primary',nargs=2,type=Path,metavar=('ROOT','POLICY'))
    parser.add_argument('--checkpoint',type=int)
    args=parser.parse_args()
    write(args.output,table(args.primary,args.checkpoint))
