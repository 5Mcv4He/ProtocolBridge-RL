"""Declare policies by training recipe, then seal their exact digests before any scoring."""
import argparse
import json
from pathlib import Path
from .plan import Plan
from .receipts import read,sha


def recipes():
    names={}
    def register(code,size,source,folder,panels):
        assert code not in names
        names[code]=dict(size=size,training=source,checkpoint=folder,panels=panels)
    for size in ['05','15','3']:
        register('base-'+size,size,None,None,'FBN')
    for size in ['05','3']:
        for arm in ['canonical','mixed','low24']:
            run=arm+'-'+('3v2' if size=='3' and arm=='canonical' else size)+'-21'
            register(arm+'-'+size+'-21',size,run,'step-0096','FBN' if arm=='canonical' else 'F')
    for seed in (21,22,23):
        for arm in ['canonical','mixed','fixed-a','fixed-b','low24','low24multi','mid48',
                    'easyfirst','hardfirst','format','hybrid','shared','dedup']:
            run=f'{arm}-15-{seed}'
            panels='F'
            if arm in ('canonical','mixed','low24','format','easyfirst'):
                panels+='B'
                if seed==21:
                    panels+='N'
            register(run,'15',run,'step-0096',panels)
        for arm in ('canonical','neutral'):
            run=f'r2-{arm}-{seed}'
            register(run,'15',run,'step-0288','FBN' if seed==21 else 'FB')
    for method in ('continue','strict','dense','mean'):
        run='o1-'+method
        register(run,'15',run,'step-0096' if method=='continue' else 'group-0192','FBN')
    return names


def write(f,obj):
    with f.open('x') as stream:
        json.dump(obj,stream,indent=2,sort_keys=True)


def declare(storage):
    roster=recipes()
    write(storage/'plans/roster.json',roster)
    for panel in 'FBN':
        print(panel,sum(panel in x['panels'] for x in roster.values()))


def seal(storage,assets):
    roster=read(storage/'plans/roster.json')
    assert roster==recipes()
    folders={'F':'panel-v1','B':'blocked-v1','N':'native-v1'}
    release=storage/'release'
    assert not release.exists()
    ids={}
    adapters={}
    for code,r in roster.items():
        if not r['training']:
            continue
        src=storage/'runs'/r['training']
        if code=='r2-neutral-21' and not (src/'done.json').exists():
            # The original loss check aborted before creating the first checkpoint.
            assert read(src/'guard.json')['exit_code']==1 and not list((src/'model').glob('step-*'))
            src=storage/'runs'/'r2-neutral-21-retry'
        job=read(src/'done.json')['job']
        checkpoint=src/'model'/r['checkpoint']
        data=Path(job['args'][job['args'].index('--train')+1])
        assert sha(data)==read(src/'model/config.json').get('training',read(src/'model/config.json').get('train'))
        value=sha(checkpoint/'adapters.safetensors')
        assert value==read(checkpoint/'state.json')['adapters']
        adapters[code]=checkpoint,data,value
    batches=[]
    for panel in folders:
        folder=storage/'data'/folders[panel]
        version=sha(folder/'manifest.json')
        policies=[(code,r)for code,r in roster.items()if panel in r['panels']]
        for i in range(0,len(policies),8):
            p=Plan(storage,assets,'Locked once per policy: '+panel)
            for file in ('native','probe','repairs','confirm'):
                p.pin(Path('research/phase_t1')/(file+'.py'))
            p.pin(storage/'plans/roster.json')
            p.pin(folder/'manifest.json')
            p.pin(folder/('native.jsonl' if panel=='N' else 'final.jsonl'))
            for code,r in policies[i:i+8]:
                name=panel.lower()+'-'+code
                args=['--data',folder,'--prefix',assets/'icarus','--name',name,'--release',release/'keys.json']
                if panel=='N':
                    args+=['--panel','native','--valid',p.data/'valid.jsonl']
                else:
                    args+=['--panels','final']
                value='base'
                if code in adapters:
                    path,data,value=adapters[code]
                    args+=['--adapter',path,'--training',data]
                    for file in (data,path/'state.json',path/'adapters.safetensors'):
                        p.pin(file)
                assert [r['size'],value,version] not in ids.values(),code
                ids[name]=[r['size'],value,version]
                p.job(name,'probe' if panel=='N' else 'score',r['size'],args)
            batches.append((f'confirm-{panel}-{i//8:02}',p))
    release.mkdir()
    write(release/'keys.json',dict(candidates=ids,roster=sha(storage/'plans/roster.json')))
    for name,p in batches:
        p.pin(release/'keys.json')
        p.save(storage/'plans'/(name+'.json'))
    write(release/'batches.json',[name for name,_ in batches])
    print(' '.join(name for name,_ in batches))


def verify(storage):
    release=storage/'release'
    keys=read(release/'keys.json')
    assert keys['roster']==sha(storage/'plans/roster.json')
    assert set(keys['candidates'])=={f.stem for f in release.glob('*.opened')}
    for name,(_,identity,manifest) in keys['candidates'].items():
        receipt=read(release/(name+'.opened'))
        assert receipt['policy']==identity and receipt['name']==name
        run=storage/'runs'/name
        assert read(run/'model/setup.json')['receipt']==manifest
        assert read(run/'done.json')['result']==sha(run/'model/result.json')
        if identity!='base':
            assert read(run/'model/reload.json')['adapter']==identity
    print('Verified',len(keys['candidates']),'single openings')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('storage',type=Path)
    p.add_argument('action',choices=['declare','seal','verify'])
    p.add_argument('--assets',type=Path)
    a=p.parse_args()
    if a.action=='declare':
        declare(a.storage)
    elif a.action=='seal':
        seal(a.storage,a.assets)
    else:
        verify(a.storage)
