"""Classify what happened after the first delivered public failure, without inferring intent."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

from . import reader


def transition(row,doc):
    start = doc['initial'][doc['task']['deliverable']]
    current = reader.digest(start)
    first = second = None
    for event in doc['trace']:
        if not event['executed']:
            continue
        action = event['action']
        if action['tool']=='edit':
            current = reader.digest(action['content'])
        if action['tool']!='test':
            continue
        status = event['observation']['status']
        if status=='ENV_ERROR':
            continue
        if first is None:
            if status in ('INVALID','FAIL') and event['observation_delivered']:
                first = (status,current,event['action_index'])
        elif second is None:
            second = (status,current,event['action_index'])
    reader.require(not row['submitted'] or current==row['source'],'Different final file')
    if not first:
        return None
    if second:
        outcome = 'same' if first[1]==second[1] else 'changed_'+second[0]
    else:
        outcome = 'no_next_result'
    return dict(trial=row['trial'],family=row['family'],activity=row['activity'],
                cohort=row['cohort'],object=row['object'],feedback=row['feedback'],
                first=first[0],step=first[2],response=outcome,next_step=second and second[2],
                final_differs=current!=first[1],disposition=row['disposition'],
                untested=row['untested'],repair=row['repair'],tokens=row['tokens'])


def group(items):
    return dict(seen=len(items),next_result=Counter(x['response'] for x in items),
                outcomes=Counter(x['disposition'] for x in items),
                untested=sum(x['untested'] for x in items),repair=sum(x['repair'] for x in items),
                tokens=sum(x['tokens'] for x in items))


def report(records,axis):
    groups = defaultdict(list)
    for z in records:
        if z:
            groups[z['first']].append(z)
    return {failure:dict(total=group(rows),strata={
              k:group([s for s in rows if s[axis]==k]) for k in sorted({s[axis] for s in rows})})
            for failure,rows in groups.items()}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study',type=Path)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--by',choices=('family','cohort','object','feedback','activity'),default='family')
    parser.add_argument('--events',action='store_true')
    args = parser.parse_args()
    reader.require(json.loads((args.study/'manifest.json').read_text())['schema']=='engineering-observations-2',
                   'Requires full study')
    rows = [transition(r,d) for r,d in reader.load(args.study,args.sha256)]
    if args.events:
        for row in rows:
            if row:
                print(json.dumps(row))
    else:
        print(json.dumps(report(rows,args.by),indent=2))
