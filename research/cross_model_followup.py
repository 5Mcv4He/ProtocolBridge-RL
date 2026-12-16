"""Keep adaptive branches separate from their parent trials, including held-out evaluations."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.cross_model_v1 import exchange
from research.cross_model_v1.episode import read,sha
from research.cross_model_v1.transport import require
from research.bridge_phase.window import status
from research.bridge_phase.generate import generate
from research.cross_model_checkpoint import dump, RATES
from research.cross_model_budget_stop import interruption
from research.cross_model_append import produce, extract
from research.cross_model_extension import qualify
from research.cross_model_effort import changes,usage


def publish(folder,out,planfile):
    scope=read(folder/planfile)
    anchor=sha(folder/planfile)
    prefix='phase' if planfile=='scope.json' else 'append'
    for slot in scope['schedule']:
        if prefix=='phase' and slot==scope['schedule'][-1] and (folder/'interrupted.json').is_file():
            stopped=interruption(folder)
            require(stopped==read(folder/'interrupted.json'),'Unverified budget stop')
            dump(out/'interruptions'/(slot['trial']+'.json'),stopped)
            continue
        require(status(folder,slot,anchor)=='sealed','Incomplete adaptive arm')
        name=slot['trial']
        d=folder/name
        projection=read(d/'projection.json')
        require(read(d/'plan.json')['scope']==anchor and projection['plan']==sha(d/'plan.json')
                and projection['audit']==read(d/'result.json'),'Unmatched episode')
        exchange.replay(projection)
        dump(out/'training'/(name+'.json'),projection)
        if projection['audit']['submitted']:
            held=read(d/'evaluation.json')
            require(held['source']==projection['audit']['source'] and held['receipt']==sha(d/'reserved.json'),
                    'Unbound reserved evidence')
            dump(out/'evaluation'/(name+'.json'),held)
    dump(out/(prefix+'-scope.json'),scope)


def rebuild(out):
    append = read(out/'append-scope.json')
    phase = read(out/'phase-scope.json')
    require(append['admission']==sha(out/'append-controls.json')
            and phase['controls']==sha(out.parent/'phase-controls.json'), 'Changed control bank')
    controls = read(out/'append-controls.json')
    require(len(controls)==18 and len({r['receipt'] for r in controls})==18, 'Reused receipt')
    for provider in ('deepseek','qwen'):
        info = extract(provider)
        qualify(controls,info)
        require(all(r['trial']==info['trial'] for r in controls if r['origin']==info['source']),
                'Foreign control origin')
    totals=Counter()
    results=[]
    ids=set()
    by_arm={}
    for branch in ('phase','append'):
        path=out/(branch+'-scope.json')
        scope=read(path)
        for slot in scope['schedule']:
            name=slot['trial']
            provider=slot['provider']
            require(name not in ids and name==Path(name).name,'Bad trial identity')
            ids.add(name)
            stopped=out/'interruptions'/(name+'.json')
            if stopped.is_file():
                stop=read(stopped)
                require(branch=='phase' and slot==scope['schedule'][-1] and stop['trial']==name
                        and stop['provider']==provider and stop['plan']==sha(path)
                        and stop['category']=='phase_token_reserve' and stop['reward'] is None
                        and stop['submitted'] is False and stop['unsent_requests']==1
                        and stop['limit']==scope['per_provider_tokens']
                        and not (out/'training'/(name+'.json')).exists()
                        and not (out/'evaluation'/(name+'.json')).exists(), 'Invalid interruption')
                meter=usage(stop['requests'])
                previous=sum(r['usage']['tokens'] for r in results if r['provider']==provider)
                total=previous+meter['tokens']
                require(total==stop['prior_and_current_tokens'] and total<stop['limit']<total+stop['next_request_reserve'],
                        'Budget mismatch')
                u,v=RATES[provider]
                estimated=meter['prompt']*u+meter['output']*v
                totals.update(trials=1,tokens=meter['tokens'],requests=len(stop['requests']),null=1,
                              interruptions=1,undiscounted_micro_cny=estimated)
                task_id='read_phase_'+slot['arm']
                by_arm.setdefault(task_id,{})[provider]='interrupted'
                results.append(dict(trial=name,task=task_id,provider=provider,branch=branch,
                                    category=stop['category'],reward=None,usage=meter,receipt=sha(stopped)))
                continue
            with TemporaryDirectory() as tmp:
                starter=Path(tmp)/'starter'
                if branch=='phase':
                    condition=generate(starter,slot['arm'])
                    require(condition in scope['conditions'],'Unknown checker arm')
                    task=condition['task']
                else:
                    task=produce(starter,slot['parent'])
                    require(sha(starter/'tests.json')==slot['source'],'Unmatched repair origin')
                row=read(out/'training'/(name+'.json'))
                require(row['task']==task and row['provider']==provider and row['trial']==name
                        and row['initial']=={p.name:p.read_bytes().decode() for p in starter.iterdir()},
                        'Changed starting materials')
            r=exchange.analyze(row)
            require(r['server_models']==[scope['models'][provider]] and row['limits']==scope['limits'],
                    'Model or limits changed')
            artifact=out/'evaluation'/(name+'.json')
            require(artifact.exists()==r['submitted'],'Missing or extra evaluation')
            if r['submitted']:
                held=read(artifact)
                require(held['trial']==name and held['source']==r['source'],'Different held-out source')
            meter=usage(row['requests'])
            u,v=RATES[provider]
            estimated=meter['prompt']*u+meter['output']*v
            edits=changes(row)
            outcome='null' if r['reward'] is None else 'pass' if r['reward']==1 else 'fail'
            totals.update(trials=1,tokens=meter['tokens'],submitted=int(r['submitted']),
                          verified_repair=int(r['verified_repair']),requests=r['requests'],
                          undiscounted_micro_cny=estimated)
            totals[outcome]+=1
            results.append(dict(trial=name,task=r['task'],branch=branch,provider=provider,
                                status=r['test_status'],edits=edits,category=r['category'],reward=r['reward'],
                                source=r['source'],verified_repair=r['verified_repair'],
                                seconds=r['seconds'],api_seconds=r['api_seconds'],usage=meter,
                                undiscounted_micro_cny=estimated,projection=sha(out/'training'/(name+'.json'))))
            cell=by_arm.setdefault(r['task'],{})
            require(provider not in cell,'Repeated provider')
            cell[provider]=outcome
    require(len(by_arm)==5 and all(set(v)=={'deepseek','qwen'} for v in by_arm.values()),'Truncated schedule')
    return dict(schema='adaptive-bridge-repairs-v1',totals=totals,by_arm=by_arm,results=results)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--export-from',type=Path)
    a=p.parse_args()
    if a.export_from:
        for f in ('scope.json','append-scope.json'):
            publish(a.export_from,a.out,f)
        dump(a.out/'inventory.json',rebuild(a.out))
    result=rebuild(a.out)
    require(result==read(a.out/'inventory.json'),'Summary drift')
    print(dict(result['totals']))
