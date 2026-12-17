"""Export sealed, contiguous prefixes. Keep the compatibility pair outside the main matrix."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from research import cross_model_interrupt as interrupt
from research.cross_model_effort import changes, usage
from research.cross_model_v1 import campaign, exchange, pairs, report
from research.cross_model_v1.episode import read, sha
from research.cross_model_v1.transport import MODELS, require

PILOT = 'qwen-compatibility-swd'
HOME = report.HOME
RATES = {'deepseek': (2, 8), 'qwen': (10, 30)}


def pilot_slot(matrix):
    return dict(next(s for s in matrix if s['provider']=='qwen' and s['repeat']==1
                     and s['task']==campaign.PILOT), trial=PILOT)


def validate(row, slot, entry):
    require(row['trial']==slot['trial'] and row['provider']==slot['provider']
            and row['task']['task_id']==slot['task']==entry['task_id']
            and row['task']['deliverable']==entry['file']
            and row['limits']['tests']==entry['public_tests']
            and row['feedback']=='category' and row['schema']=='cross-model-tools-v1'
            and all(row[k] is None for k in ('invoice','behavior_probabilities','token_ids','exact_weights')),
            'Changed identity, conditions or provenance')
    for name, key in [('spec.md','spec'), (entry['file'],'initial')]:
        require(sha256(row['initial'][name].encode()).hexdigest()==entry[key], 'Wrong visible material')
    result = exchange.analyze(row)
    require(result['server_models']==[MODELS[slot['provider']]], 'Unexpected service identity')
    return result


def grade_cost(value):
    """Only include timings backed by an exit or explicit wall time. Never include logs."""
    groups = {'compile': [], 'simulation': []}
    for name, samples in groups.items():
        if name+'_exit' in value or name+'_seconds' in value or name+'_wall_seconds' in value:
            samples.append(value.get(name+'_seconds', value.get(name+'_wall_seconds')))
    if value.get('schema')=='ahb-independent-grade-v1':
        if not groups['compile'] and 'exit_code' in value.get('compile',{}):
            groups['compile'].append(value['compile'].get('wall_seconds'))
        if not groups['simulation']:
            groups['simulation'].extend(r['execution'].get('wall_seconds') for r in value['runs']
                                        if 'exit_code' in r.get('execution',{}))
    for samples in groups.values():
        require(all(x is None or type(x) in (float,int) and math.isfinite(x) and x>=0 for x in samples),
                'Invalid tool duration')
    return groups


def dump(path, obj):
    content = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n'
    require(not re.search(r'/(?:Users|home|opt|tmp)/|\bsk-[\w.-]{12,}|BEGIN .*PRIVATE KEY|\.local/',content),
            'Review projection before export')
    if path.exists():
        require(path.read_text()==content, 'Cannot overwrite frozen evidence')
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x') as stream:
            stream.write(content)


def export_one(dest, folder, policy, slot, entry):
    trial = slot['trial']
    require(campaign.inspect_trial(folder,slot,sha(policy))=='sealed', 'Unsealed trial')
    config = read(policy)
    plan = read(folder/'plan.json')
    row = read(folder/'projection.json')
    require(read(folder.parent/'policy.json')==config and Path(config['root']).resolve()==folder.parent.resolve()
            and config['mode']==('compatibility' if trial==PILOT else 'paired')
            and config['index']==sha(HOME/'registry/index.json')
            and slot['task'] in config['enabled']
            and plan==dict(inputs=entry,profile=config['bindings'],budget=config['providers'][slot['provider']])
            and row['plan']==sha(folder/'plan.json') and row['audit']==read(folder/'result.json'),
            'Unbound trial or policy')
    result = validate(row,slot,entry)
    raw = sorted(folder.glob('api-*.json'))
    require(len(raw)==len(row['requests']), 'Missing request')
    for path, call in zip(raw,row['requests']):
        event = read(path)
        response = event['response']
        require(response['usage']==call['response']['usage'] and response['model']==call['response']['model']
                and response['choices']==call['response']['choices'] and event['started']==call['started']
                and exchange.digest(response['id'])==call['response']['id']
                and exchange.digest(event['request'])==call['request'], 'Altered service receipt')
    receipts = {}
    for name, public in [*row['public'].items(), ('terminal',row['terminal'])]:
        source = folder/'terminal.json' if name=='terminal' else folder/'session'/name/'result.json'
        value = read(source)
        require(exchange.receipt(value)==public, 'Unbound engineering grade')
        timer = folder/(name+'-timing.json')
        receipts[name] = dict(digest=sha(source), tools=grade_cost(value),
                              seconds=read(timer)['seconds'] if timer.exists() else None)
    paths = {}
    payloads = {'training': row, 'accounting': dict(seal=sha(folder/'completion.json'),
                plan=row['plan'], policy=sha(policy), grades=receipts)}
    if result['submitted']:
        reserved = read(folder/'reserved.json')
        require(reserved['source_sha256']==result['source'], 'Reserved source mismatch')
        payloads['evaluation']=dict(trial=trial,receipt=sha(folder/'reserved.json'),source=result['source'],
                                    category=reserved['category'],reward=reserved['reward'])
        require(payloads['evaluation']==read(folder/'evaluation.json'),'Reserved result mismatch')
    for group, data in payloads.items():
        path = dest/group/(trial+'.json')
        dump(path,data)
        paths[group]=sha(path)
    return paths


def interrupted(row, slot, entry):
    """Replay the last unanswered tool result. No terminal or held-out data exist."""
    from tempfile import TemporaryDirectory
    from research import cross_model_rate as rate
    missing = rate.notice(row)
    expected=dict(task_id=entry['task_id'],deliverable=entry['file'])
    if entry['kind']=='generated':
        expected.update(profile='package',public_tests=entry['public_tests'])
    elif entry['kind']=='finite':
        expected['profile']='finite'
    else:
        require(entry['kind']=='activity' and entry['public_tests']==campaign.LIMITS['tests'],
                'Unexpected activity profile')
    require(row['schema']=='public-simulation-interruption-v1' and row['reward'] is None
            and row['submitted'] is False and row['category']==(rate.service_status(missing) if missing else row['trace'][-1]['observation']['category'])
            and row['task']==expected
            and row['provider']==slot['provider'] and row['trial']==slot['trial']
            and set(row['initial'])=={'spec.md',entry['file']},'Foreign interruption')
    used=[]
    grades=[]
    def send(i,body,timeout):
        r=row['requests'][i-1]
        require(r['request']==exchange.digest(body) and r['response']['model']==MODELS[slot['provider']],
                'Interrupted request mismatch')
        used.append(i)
        return r['response']
    def grade(src,dest,role):
        value=row['public'][dest.name]
        require(role==value.get('evaluation_role',role)=='public' and sha(src)==value['source_sha256'],
                'Interrupted grade mismatch')
        grades.append(dest.name)
        return value
    with TemporaryDirectory() as temp:
        files={}
        for name,k in [('spec.md','spec'),(entry['file'],'initial')]:
            path=Path(temp)/name
            require(path.parent==Path(temp),'Unsafe filename')
            path.write_bytes(row['initial'][name].encode())
            require(sha(path)==entry[k],'Wrong interrupted material')
            files[name]=path
        if missing:
            require(missing['index']==len(row['requests'])+1,'Unbound service stop')
            candidate=rate.replay(row['task'],files,row['provider'],send,grade,row['trace'],missing)
        else:
            candidate=interrupt.replay(row['task'],files,row['provider'],send,grade,row['trace'])
        require(candidate==row['candidate']
                and len(used)==len(row['requests']) and set(grades)==set(row['public']),
                'Incomplete interruption')
    return dict(slot, reviewed=False, submitted=False, reward=None, category=row['category'],
                usage=usage(row['requests']), candidate=row['candidate'])


def analyze(dest,manifest):
    entries,matrix=campaign.inventory(HOME/'registry')
    old=report.verify()
    require(old==read(HOME/'inventory.json') and manifest['registry']==sha(HOME/'registry/index.json')
            and manifest['baseline']==sha(HOME/'inventory.json'), 'Changed baseline')
    files=manifest['files']
    n=len(files)-1
    slots=[pilot_slot(matrix), *matrix[:n]]
    require(0<=n<=len(matrix) and list(files)==[s['trial'] for s in slots], 'Incomplete prefix')
    main={}
    policies=set()
    totals={}
    artifacts=set()
    evidence=set()
    for slot in slots:
        trial=slot['trial']
        entry=entries[slot['condition']]
        hashes=files[trial]
        def get(group):
            path=dest/group/(trial+'.json')
            require(sha(path)==hashes[group], 'Changed projection')
            return read(path)
        if set(hashes)=={'interruptions'}:
            require(trial!=PILOT,'Compatibility needs a complete trace')
            stop=get('interruptions')
            main[trial]=interrupted(stop,slot,entry)
            policies.add(stop['policy'])
            for call in stop['requests']:
                rid=call['response']['id']
                require(rid not in evidence,'Repeated provider receipt')
                evidence.add(rid)
            continue
        row=get('training')
        record=validate(row,slot,entry)
        info=get('accounting')
        require(info['plan']==row['plan'] and set(info['grades'])=={'terminal',*row['public']},
                'Inconsistent grade accounting')
        require(info['seal'] not in evidence,'Repeated seal')
        evidence.add(info['seal'])
        for request in row['requests']:
            receipt=request['response']['id']
            require(receipt not in evidence,'Repeated provider receipt')
            evidence.add(receipt)
        if record['submitted']:
            held=get('evaluation')
            require(held['source']==record['source'] and held['trial']==trial
                    and held['receipt'] not in {g['digest'] for g in info['grades'].values()},
                    'Wrong evaluation binding')
        require(set(hashes)==({'training','accounting','evaluation'} if record['submitted']
                             else {'training','accounting'}),'Wrong data partition')
        if trial==PILOT:
            reference=read(HOME/'training/swd.json')
            require(row['initial']==reference['initial'] and row['limits']==reference['limits']
                    and row['task']==reference['task'] and row['audit']['submitted']
                    and {a['action']['tool'] for a in row['trace'] if a['executed']}==
                    {'read','edit','test','submit'},'Not a matching pilot')
            pilot=record
            continue
        policies.add(info['policy'])
        eff=changes(row)
        meter=usage(row['requests'])
        prices=RATES[slot['provider']]
        estimate=meter['prompt']*prices[0]+meter['output']*prices[1]
        cost=dict(undiscounted_micro_cny=estimate,cache_reports=meter['cache_reports'],
                  cached_input=meter['cached_input'])
        for tool in ('compile','simulation'):
            samples=[v for g in info['grades'].values() for v in g['tools'][tool]]
            measured=[v for v in samples if v is not None]
            cost[tool]=dict(reports=len(samples),timed=len(measured),
                            seconds=sum(measured) if measured else None)
        for k in ('training_compile_seconds','training_simulation_seconds'):
            record.pop(k,None)
        record.update(reviewed=True,condition=slot['condition'],base=entry['base'],family=entry['family'],
                      repeat=slot['repeat'],changes=eff,cost=cost)
        main[trial]=record
        counts=totals.setdefault(slot['provider'],Counter())
        counts['undiscounted_micro_cny']+=estimate
        counts['after_test_budget']+=eff['after_test_budget']
        counts['revisited']+=eff['revisited']
        if record['submitted']:
            artifacts.add(record['source'])
    require(len(policies)<=1,'Mixed paired policies')
    incomplete=sum(not r['reviewed'] for r in main.values())
    for r in main.values():
        if not r['reviewed']:
            meter=r['usage']
            a,b=RATES[r['provider']]
            counts=totals.setdefault(r['provider'],Counter())
            counts['interrupted_tokens']+=meter['tokens']
            counts['undiscounted_micro_cny']+=meter['prompt']*a+meter['output']*b
    return dict(schema='paired-prefix-v1',baseline=manifest['baseline'],records=old['records']+1+n,
                available_tool_trajectories=old['available_tool_trajectories']+1+n-incomplete,
                interrupted=incomplete,
                compatibility_increment=pilot,primary_trials=n,not_in_checkpoint=len(matrix)-n,
                distinct_submitted_files=len(artifacts),primary_cost_and_edits=totals,
                summary=pairs.pair_summary(entries,matrix,main),results=main)


def build(dest,home,count):
    entries,matrix=campaign.inventory(HOME/'registry')
    require(type(count) is int and 0<=count<=len(matrix),'Invalid cutoff')
    files={}
    for slot in [pilot_slot(matrix), *matrix[:count]]:
        trial=slot['trial']
        root,policy=('qwen-pilot','qwen-policy') if trial==PILOT else ('primary','paired-policy')
        source=home/'interruptions'/(trial+'.json')
        if source.exists():
            stop=read(source)
            d=home/root/trial
            require(stop['policy']==sha(home/(policy+'.json')) and stop['plan']==sha(d/'plan.json')
                    and read(d/'slot.json')==dict(slot=slot,policy=stop['policy'])
                    and stop['receipt']==exchange.digest(campaign.evidence_files(d))
                    and campaign.inspect_trial(d,slot,stop['policy'])=='review_required',
                    'Changed interrupted attempt')
            interrupted(stop,slot,entries[slot['condition']])
            path=dest/'interruptions'/source.name
            dump(path,stop)
            files[trial]={'interruptions':sha(path)}
            continue
        files[trial]=export_one(dest,home/root/trial,home/(policy+'.json'),slot,entries[slot['condition']])
    manifest=dict(registry=sha(HOME/'registry/index.json'),baseline=sha(HOME/'inventory.json'),files=files)
    result=analyze(dest,manifest)
    dump(dest/f'manifest-{count:04d}.json',manifest)
    dump(dest/f'inventory-{count:04d}.json',result)
    return result


def verify(dest,count):
    manifest=read(dest/f'manifest-{count:04d}.json')
    result=analyze(dest,manifest)
    require(result['primary_trials']==count and result==read(dest/f'inventory-{count:04d}.json'),
            'Checkpoint does not replay')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('count',type=int)
    p.add_argument('--export-from',type=Path)
    args=p.parse_args()
    if args.export_from:
        build(args.directory,args.export_from,args.count)
    result=verify(args.directory,args.count)
    print(json.dumps({k:result[k] for k in ('records','available_tool_trajectories',
                                            'primary_trials','not_in_checkpoint')}))
