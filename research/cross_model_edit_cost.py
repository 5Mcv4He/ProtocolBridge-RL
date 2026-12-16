"""Measure hosted requests spent entirely on byte-identical edits, without inferring savings."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256

from research.cross_model_checkpoint import HOME, dump, read, sha, require
from research.cross_model_v1 import exchange
from research.cross_model_v1.transport import calls, metering

ROOT = HOME/'paired-study'
FOLDERS = dict(primary='',phase='derived',append='derived',validation='validation',
               continuation='continuation',recovery='recovery')


def measure(row):
    info = exchange.analyze(row)
    source = sha256(row['initial'][row['task']['deliverable']].encode()).hexdigest()
    seen = {source}
    previous = set()
    events = row['trace']
    counter = Counter()
    detail = []
    position = 0
    for n,r in enumerate(row['requests'],1):
        batch, _ = calls(r['response'])
        prompt, output, total = metering(r['response'])
        counter.update(requests=1,tokens=total)
        repeats = []
        delivered = set()
        for call in batch:
            if position==len(events):
                require(n==len(row['requests']) and row['audit']['stop'] in ('action_limit','submitted'),
                        'Unexpected ignored call')
                counter.update(ignored=1)
                continue
            event = events[position]
            position += 1
            if not event['executed']:
                counter.update(refused=1)
                continue
            tool = event['action']['tool']
            require(call['function']['name']==tool and event['action_index']==position,'Wrong action order')
            if tool=='test':
                counter.update(tests=1)
            if tool!='edit':
                continue
            counter.update(edits=1)
            actual = sha256(event['action']['content'].encode()).hexdigest()
            require(actual==event['observation']['source_sha256'],'Changed applied bytes')
            if source==actual:
                repeats.append(position)
                counter.update(unchanged=1)
                if counter['tests']==row['limits']['tests']:
                    counter.update(unchanged_after_last_test=1)
                if actual in previous:
                    counter.update(after_delivered_same_hash=1)
            elif actual in seen:
                counter.update(restored=1)
            else:
                counter.update(novel=1)
            if event['observation_delivered']:
                delivered.add(actual)
            seen.add(actual)
            source = actual
        previous.update(delivered)
        if repeats:
            pure = len(repeats)==len(batch)
            detail.append(dict(request=n,actions=repeats,exclusive=pure))
            if pure:
                counter.update(exclusive_requests=1,exclusive_prompt=prompt,exclusive_output=output,
                               exclusive_tokens=total,exclusive_request_seconds=r['seconds'])
            else:
                counter.update(mixed_requests=1)
    require(position==len(events) and counter['tokens']==info['reported_tokens']
            and counter['edits']==info['edits'],'Action or token imbalance')
    return dict(trial=info['trial'],provider=info['provider'],task=info['task'],counts=counter,detail=detail)


def build(n):
    anchor = ROOT/f'cohorts-{n:04d}-10.json'
    rec = ROOT/f'recovery/summary-{n:04d}-06.json'
    prior,extra = read(anchor),read(rec)
    require(extra['upstream']==sha(anchor) and prior['primary']==extra['primary']==n,'Wrong prefix')
    trials, excluded = {}, []
    totals = defaultdict(Counter)
    for r in prior['rows']+extra['rows']:
        key, branch = r['trial'],r['branch']
        require(key not in trials and key not in excluded,'Duplicate trial')
        if 'interruption_review_only' in r['uses']:
            excluded.append(key)
            continue
        f = ROOT/FOLDERS[branch]/'training'/(key+'.json')
        item = measure(read(f))
        require(all(item[k]==r[k] for k in ('provider','trial','task')) and item['counts']['tokens']==r['tokens'],
                'Different trial')
        trials[key] = dict(**item,branch=branch,projection=sha(f))
        for group in [branch,'all']:
            totals[group].update(item['counts'])
            totals[group].update(trajectories=1,with_no_change=int(bool(item['detail'])))
    return dict(schema='paired-byte-repetition-v1',primary=n,upstream=[sha(anchor),sha(rec)],
                analyzer=sha(__file__),totals=dict(totals),excluded=excluded,trials=trials)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('n',type=int)
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    data = build(args.n)
    output = ROOT/f'edit-cost-{args.n:04d}.json'
    if args.write:
        dump(output,data)
    require(read(output)==data,'Different attribution')
    print(data['totals']['all'])
