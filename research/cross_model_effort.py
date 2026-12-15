"""Account for missing responses, post-budget edits and observed resource use separately."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from research.cross_model_v1 import campaign, exchange, pairs, report
from research.cross_model_v1.episode import read, sha
from research.cross_model_v1.transport import MODELS, digest, metering, require


def changes(item):
    """Keep repeated bytes, revisiting earlier work, and new untested bytes separate."""
    stats=exchange.analyze(item)
    current=sha256(item['initial'][item['task']['deliverable']].encode()).hexdigest()
    known={current}
    tested=set()
    exhausted=False
    events=[]
    for action in item['trace']:
        if not action['executed']:
            continue
        obs=action['observation']
        tool=action['action']['tool']
        if tool=='edit':
            new=obs['source_sha256']
            change='unchanged' if new==current else 'revisited' if new in known else 'new'
            current=new
            known.add(new)
            events.append(dict(index=action['action_index'],source=new,change=change,after_budget=exhausted))
        elif tool=='test':
            require(current==obs['source_sha256'],'Wrong test artifact')
            if obs['status'] in ('PASS','FAIL'):
                tested.add(current)
            exhausted=obs['remaining_test_calls']==0
        elif tool=='submit':
            require(current==stats['source']==obs['source_sha256'],'Wrong submitted artifact')
    statuses=Counter(e['change'] for e in events)
    return dict(edits=len(events),unchanged=statuses['unchanged'],revisited=statuses['revisited'],
                new_content=statuses['new'],after_test_budget=sum(e['after_budget'] for e in events),
                distinct_edited_without_binary_public=len({e['source'] for e in events}-tested),
                binary_public_for_submission=stats['source'] in tested if stats['submitted'] else None,
                submitted=stats['submitted'],reward=stats['reward'],category=stats['category'])


def usage(requests):
    observed=Counter()
    cache=[]
    for q in requests:
        v=q['response']
        prompt,output,total=metering(v)
        observed.update(prompt=prompt,output=output,tokens=total)
        u=v['usage']
        hit=u.get('prompt_cache_hit_tokens')
        alternate=(u.get('prompt_tokens_details') or {}).get('cached_tokens')
        if hit is None:
            hit=alternate
        require(alternate is None or alternate==hit,'Cache fields disagree')
        if hit is not None:
            require(type(hit) is int and 0<=hit<=prompt,'Invalid cache accounting')
            cache.append(hit)
    return dict(responses=len(requests),tokens=observed['tokens'] if requests else None,
                prompt=observed['prompt'] if requests else None,output=observed['output'] if requests else None,
                cache_reports=len(cache),cached_input=sum(cache) if cache else None)


def attempt(folder,slot,policy_hash,reviewed):
    """A saved outbound request alone does not prove service acceptance, completion or billing."""
    require(not folder.is_symlink() and folder.name==slot['trial'],'Wrong trial directory')
    if (folder/'slot.json').exists():
        require(read(folder/'slot.json')==dict(slot=slot,policy=policy_hash),'Different trial')
    else:
        require(not reviewed and not list(folder.glob('api-*.json')),'Unbound request')
    files=sorted(folder.glob('api-*.json'))
    replies=[]
    for i,f in enumerate(files,1):
        entry=read(f)
        require(f.name=='api-%02d.json'%i and entry['request']['model']==MODELS[slot['provider']]
                and entry.get('started') is not None,'Unexpected request')
        if 'response' not in entry:
            require(i==len(files) and not reviewed,'Incomplete response in history')
            break
        replies.append(entry)
    if reviewed:
        require(bool(replies),'Sealed trial without provider response')
    valid=[]
    for q in replies:
        try:
            metering(q['response'])
        except (KeyError,TypeError,ValueError):
            require(not reviewed,'Missing usage in sealed trial')
        else:
            valid.append(q)
    info=usage(valid)
    info.update(request_records=len(files),pending_receipts=len(files)-len(replies),
                responses=len(replies),unmetered=len(replies)-len(valid))
    return info,replies


def measurements(projection):
    resource=usage(projection['requests'])
    require(resource['tokens']==projection['audit']['reported_tokens'],'Unexpected usage')
    grades=[*projection['public'].values(),projection['terminal']]
    tools={}
    for stage in ('compile','simulation'):
        key=stage+'_exit'
        evidence=[g[key] for g in grades if type(g.get(key)) is int]
        times=[g.get(stage+'_seconds',g.get(stage+'_wall_seconds')) for g in grades]
        timed=[v for v in times if v is not None]
        require(all(type(t) in (int,float) and 0<=t<float('inf') for t in timed),'Invalid duration')
        tools[stage]=dict(exit_reports=len(evidence),time_reports=len(timed),
                          recorded_seconds=sum(timed) if timed else None)
    return dict(provider=projection['provider'],trial=projection['trial'],**changes(projection),
                **resource,elapsed=projection['seconds'],tool_receipts=tools)


def aggregate(rows):
    result={}
    for provider in MODELS:
        items=[r for r in rows if r['provider']==provider]
        measured=[r for r in items if 'reward' in r]
        binary=[r for r in measured if r['reward'] is not None]
        success=sum(r['reward']==1 for r in binary)
        responding=sum(bool(r['responses']) for r in items)
        tokens=[r['tokens'] for r in items if r['tokens'] is not None]
        result[provider]=dict(attempts=len(items),with_response=responding,
             without_response=len(items)-responding,reviewed=len(measured),binary=len(binary),
             null_rewards=len(measured)-len(binary),unsealed=len(items)-len(measured),success=success,
             reported_tokens=sum(tokens) if tokens else None,
             unmetered_responses=sum(r.get('unmetered',0) for r in items),
             missing_request_receipts=sum(r.get('pending_receipts',0) for r in items),
             success_per_responding=success/responding if responding else None,
             success_per_binary=success/len(binary) if binary else None)
    return result


def collect(primary=None):
    home=report.HOME
    details=[]
    if primary is None:
        inventory=read(home/'inventory.json')
        require(report.verify()==inventory,'Different pilots')
        for key,h in inventory['direct_projection'].items():
            path=home/'training'/key
            require(sha(path)==h,'Wrong projection')
            details.append(measurements(read(path)))
        scope='pilot'
    else:
        root,policy=primary
        h=sha(policy)
        reg=home/'registry'
        scope='paired'
        records=pairs.collect(reg,root,policy)['results']
        for slot in campaign.inventory(reg)[1]:
            label=slot['trial']
            if label not in records:
                continue
            folder=root/label
            reviewed=records[label]['reviewed']
            evidence,replies=attempt(folder,slot,h,reviewed)
            if reviewed:
                row=read(folder/'projection.json')
                require(campaign.inspect_trial(folder,slot,h)=='sealed','Trial changed during accounting')
                require(len(row['requests'])==len(replies),'Request count changed')
                for public,receipt in zip(row['requests'],replies):
                    response=receipt['response']
                    require(public['request']==digest(receipt['request']) and
                            public['response']['id']==digest(response['id']) and
                            all(public['response'][k]==response[k] for k in ('model','choices','usage')),
                            'Mismatched response')
                require(campaign.inspect_trial(folder,slot,h)=='sealed','Receipt set changed')
                details.append(dict(measurements(row),**evidence))
            else:
                details.append(dict(trial=label,provider=slot['provider'],**evidence))
        require(sha(policy)==h,'Policy changed')
    return dict(scope=scope,source=sha(__file__),summary=aggregate(details),trials=details)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--primary',nargs=2,type=Path,metavar=('ROOT','POLICY'))
    args=p.parse_args()
    data=collect(args.primary)
    with args.output.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')
    print(data['summary'])
