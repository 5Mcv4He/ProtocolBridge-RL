"""Separate validation engineering, paired primary experiments, and independent evaluation."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME, RATES, dump
from research.cross_model_effort import changes,usage
from research.cross_model_challenges import pin, witness, word, status, exchange, read, sha, require, MODELS
from research.cross_model_v1.episode import save

OUT=HOME/'paired-study/validation'
GENERATE={'witness':witness.produce,'word':word.material,'rffe':pin.material}


def check_plan(path):
    scope=read(path)
    require(scope['schema']=='adaptive-validation-v2' and scope['models']==MODELS,'Unexpected validation plan')
    expected=[]
    for i,(arm,make) in enumerate(GENERATE.items()):
        for provider in list(MODELS)[::-1 if i else 1]:
            expected.append(dict(arm=arm,provider=provider,trial=provider+'-isolate-'+arm))
        with TemporaryDirectory() as tmp:
            require(make(Path(tmp)/'starter')==scope['tasks'][arm],'Changed starting materials')
    require(scope['schedule']==expected,'Schedule mismatch')
    for name,h in scope['sources'].items():
        require(Path(name).name==name and sha(Path(__file__).parent/name)==h,'Implementation mismatch')
    for name,h in scope['controls'].items():
        require(Path(name).name==name and sha(OUT.parent/name)==h,'Control mismatch')
    return scope


def export(directory,count):
    path=directory/'plan.json'
    scope=check_plan(path)
    require(0<=count<=len(scope['schedule']),'Outside validation schedule')
    dump(OUT/'scope.json',scope)
    require(sha(OUT/'scope.json')==sha(path),'Projection changed scope')
    for slot in scope['schedule'][:count]:
        name=slot['trial']
        require(status(directory,slot,sha(path))=='sealed','Unsealed validation record')
        trial=directory/name
        row=read(trial/'projection.json')
        require(row['plan']==sha(trial/'plan.json') and row['audit']==read(trial/'result.json'),
                'Plan or audit mismatch')
        dump(OUT/'training'/(name+'.json'),row)
        if row['audit']['submitted']:
            held=read(trial/'evaluation.json')
            grade=read(trial/'reserved.json')
            require(held==dict(trial=name,source=row['audit']['source'],receipt=sha(trial/'reserved.json'),
                    reward=grade['reward'],category=grade['category']) and
                    grade['source_sha256']==held['source'],'Unbound reserved evaluation')
            dump(OUT/'evaluation'/(name+'.json'),held)


def aggregate(count):
    path=OUT/'scope.json'
    scope=check_plan(path)
    require(0<=count<=len(scope['schedule']),'Out of range')
    totals=Counter()
    rows=[]
    for slot in scope['schedule'][:count]:
        name,arm,provider=slot['trial'],slot['arm'],slot['provider']
        source=OUT/'training'/(name+'.json')
        row=read(source)
        with TemporaryDirectory() as tmp:
            initial=Path(tmp)/'starter'
            meta=GENERATE[arm](initial)
            identity=Path(tmp)/'binding.json'
            save(identity,dict(scope=sha(path),material=meta))
            require(row['trial']==name and row['plan']==sha(identity) and row['task']==meta['task']
                    and row['initial']=={p.name:p.read_bytes().decode() for p in initial.iterdir()}
                    and row['provider']==provider and row['limits']==scope['limits'],'Condition mismatch')
        r=exchange.analyze(row)
        require(r['server_models']==[scope['models'][provider]],'Wrong service')
        held=OUT/'evaluation'/(name+'.json')
        require(held.exists()==r['submitted'],'Evaluation presence')
        if r['submitted']:
            obj=read(held)
            require(obj['trial']==name and obj['source']==r['source'],'Reserved identity mismatch')
        meter=usage(row['requests'])
        u,v=RATES[provider]
        cost=meter['prompt']*u+meter['output']*v
        totals.update(starts=1,requests=r['requests'],tokens=meter['tokens'],undiscounted_micro_cny=cost,
                      submitted=int(r['submitted']),verified_repair=int(r['verified_repair']))
        totals[{None:'null',0:'fail',1:'pass'}[r['reward']]]+=1
        rows.append(dict(**slot,task=r['task'],category=r['category'],reward=r['reward'],
                         public=r['test_status'],changes=changes(row),verified_repair=r['verified_repair'],
                         source=r['source'],tokens=meter['tokens'],seconds=r['seconds'],api_seconds=r['api_seconds'],
                         undiscounted_micro_cny=cost,projection=sha(source)))
    return dict(schema='adaptive-validation-report-v1',scope=sha(path),totals=dict(totals),rows=rows,
                pending=[s['trial'] for s in scope['schedule'][count:]])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('count',type=int)
    parser.add_argument('--export-from',type=Path)
    args=parser.parse_args()
    out=OUT/f'results-{args.count:02d}.json'
    if args.export_from:
        export(args.export_from,args.count)
        dump(out,aggregate(args.count))
    data=aggregate(args.count)
    require(data==read(out),'Changed results')
    print(data['totals'])
