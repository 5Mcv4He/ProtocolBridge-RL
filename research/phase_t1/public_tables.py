"""Create reviewable numeric evidence without prompts, answers, token IDs or private paths."""
import argparse
from collections import Counter,defaultdict
import csv
import hashlib
import math
from pathlib import Path
import re
from statistics import mean
from . import receipts as audit
from .receipts import read,rows,sha


def select(x,keys):
    return {k:x.get(k) for k in keys.split()}


def write(out,name,records):
    if not records:
        return
    keys=list(records[0])
    with (out/(name+'.csv')).open('x') as stream:
        table=csv.DictWriter(stream,fieldnames=keys,lineterminator='\n')
        table.writeheader()
        for record in records:
            assert record.keys()==records[0].keys()
            for k,v in record.items():
                if isinstance(v,bool):
                    record[k]=int(v)
                elif isinstance(v,str):
                    assert re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,84}',v),(name,k)
                elif v is not None:
                    assert isinstance(v,(int,float)) and math.isfinite(v)
            table.writerow(record)


def resource(path,job,kind,size,r):
    g=read(path/'guard.json')
    samples=rows(path/'resources.jsonl')
    assert g['exit_code']==0
    return dict(run=job,kind=kind,size=size,wall_s=g['seconds'],mlx=r['peak'],rss=g['peak_rss'],
                min_available=g['min_available'],max_pressure=max(x['kernel_pressure']for x in samples),
                swap_growth=g['peak_swap_growth'],max_response_s=g['peak_response_seconds'],
                min_disk=min(x['disk_free']for x in samples),samples=len(samples))


def supervised(d,job,size,args,tables):
    states=audit.sft(d,args)
    steps=rows(d/'steps.jsonl')
    r=read(d/'result.json')
    c=read(d/'config.json')
    n=c['accum']*r['steps']
    used=read(d/'order.json')[c['accum']*r['offset']:][:n]
    data=rows(Path(args[args.index('--train')+1]))
    seen=[data[k] for k in used]
    tables['training'].append(dict(run=job,size=size,**select(c,'parameters trainable seed lr order order_seed accum'),
          positions=n,distinct_rows=len(set(used)),prompts=len({x.get('prompt',(x.get('spec'),x.get('initial')))for x in seen}),
          contracts=len({x.get('contract',x.get('task')) for x in seen}),targets=len({x['answer'].strip()for x in seen}),
          **select(r,'offset steps nonzero tokens answers seconds'),active_s=sum(s['seconds']for s in steps),
          first8=mean(x['loss']for x in steps[:8]),last8=mean(x['loss']for x in steps[-8:]),
          loss=mean(x['loss']for x in steps),grad_min=min(x['grad_l2']for x in steps),
          grad_max=max(x['grad_l2']for x in steps),data_sha=c['training'],valid_sha=c['validation'],
          order_sha=sha(d/'order.json'),source_sha=c['source'],weight_sha=c['model']['files']['model.safetensors']['sha256'],
          steps_sha=sha(d/'steps.jsonl')))
    for state in states:
        tables['checkpoints'].append(dict(run=job,**select(state,'step valid adapters optimizer from_start')))
    for i in range(0,len(steps),8):
        chunk=steps[i:i+8]
        tables['curves'].append(dict(run=job,at=chunk[-1]['step'],n=len(chunk),
           loss=mean(s['loss']for s in chunk),grad=mean(s['grad_l2']for s in chunk),
           delta=mean(s['delta_l2']for s in chunk),seconds=sum(s['seconds']for s in chunk),
           tokens=sum(s['tokens']for s in chunk),labels=sum(s['answers']for s in chunk)))


def evaluate(d,job,size,args,tables):
    r=read(d/'result.json')
    cfg=read(d/'setup.json')
    dataset=Path(args[args.index('--data')+1])
    panel={'history-v1':'history','history-legacy-v1':'legacy','native-v1':'native','r1-v1':'pairs','r2-v1':'orth','alignment-v1':'rewritten',
           'blocked-v1':'blocked','panel-v1':'final' if 'final'in cfg['panels'] else 'development'}[dataset.name]
    origin=Path(args[args.index('--adapter')+1]) if '--adapter'in args else None
    policy='base'
    training=[]
    if origin:
        policy=read(d/'reload.json')['adapter']
        parent=origin.parent.parent
        source=read(parent/'done.json')['job']['args']
        training=rows(Path(source[source.index('--train')+1]))
        assert cfg['train']==[sha(Path(source[source.index('--train')+1]))]
        if (parent/'model/order.json').exists():
            opt=read(parent/'model/config.json')
            pos=read(parent/'model/order.json')[:read(origin/'state.json')['step']*opt['accum']]
            training=[training[i] for i in pos]
        # Online starts from full canonical; every training input already seen.
    prompts={x['prompt']for x in training}
    contracts={x['contract']for x in training}
    targets={x['answer'].strip()for x in training}
    cases=rows(d/'cases.jsonl')
    items=[x for split in cfg['panels'] for x in rows(dataset/(split+'.jsonl'))]
    tables['evaluation'].append(dict(run=job,panel=panel,size=size,policy=policy,n=len(cases),
        **select(r,'generated_tokens generation_seconds output_tps verifier_seconds cases'),
        manifest=cfg['receipt'],source=cfg['source'],cap=cfg['limit']))
    texts={}
    for i,(x,y) in enumerate(zip(cases,items,strict=True)):
        # Opaque contract codes retain repeated-measures relations, not source filenames.
        contract=hashlib.sha256(x['contract'].encode()).hexdigest()[:12]
        tables['cases-'+panel].append(dict(run=job,i=i,level=x['level'],obj=x['object'],contract=contract,
           form=y['form'],difficulty=y.get('difficulty'),prompt_seen=y['prompt'] in prompts,
           contract_seen=x['contract'] in contracts,output_seen=x['output'].strip() in targets,
           text_id=texts.setdefault(x['output'],len(texts)),length=len(x['tokens']),cap=x['stop']!='stop',
           **select(x,'delivered syntax compiled executable timeout reward total errors boundary boundary_errors original eliminated new_errors')))


def online(d,job,args,tables):
    r=read(d/'result.json')
    cfg=read(d/'config.json')
    groups=rows(d/'groups.jsonl')
    tables['online'].append(dict(run=job,**select(r,'groups samples nonzero steps rollout_tokens generation_tokens gradient_tokens seconds final groups_hash'),
        start=cfg['initial'],**select(cfg,'train seed lr temperature clip source')))
    for path in sorted(d.glob('group-*')):
        state=read(path/'state.json')
        tables['online-states'].append(dict(run=job,**select(state,'group step valid adapters optimizer')))
    for g in groups:
        tables['groups'].append(dict(run=job,**select(g,'group position step valid eligible grad_l2 clipped_l2 delta_l2 loss observed_objective generated seconds generation_seconds grade_seconds before after')))
        for k,c in enumerate(g['candidates']):
            tables['samples'].append(dict(run=job,group=g['group'],k=k,length=len(c['tokens']),
                stopped=c['stopped'],**select(c,'reward total errors boundary boundary_errors original eliminated new_errors'),
                value=g['values'][k],adv=g['advantages'][k],mean_logp=mean(c['behavior']),
                nll=g['nll'][k],error=g['nll_error'][k]))


def export(root,out,partial=False):
    if not partial:
        from .confirm import verify
        verify(root)
    audit.audit(root)
    tables=defaultdict(list)
    all_jobs={x.parent.name:read(x)['job']for x in sorted((root/'runs').glob('*/done.json'))}
    m0=root/'runs/m0v2-replica'
    if m0.exists():
        all_jobs[m0.name]=dict(module='fit',args=read(m0/'guard.json')['command'])
    for name,job in all_jobs.items():
        path=root/'runs'/name
        d=path/'model'
        args=job['args']
        kind=job['module']
        size=args[args.index('--size')+1]
        result=read(d/'result.json')
        tables['resources'].append(resource(path,name,kind,size,result))
        if kind=='fit':
            supervised(d,name,size,args,tables)
        elif kind in ('score','probe'):
            evaluate(d,name,size,args,tables)
        elif kind=='online':
            online(d,name,args,tables)
        else:
            raise ValueError(kind)
    for i,x in enumerate(read(root/'audit/shortcut.json')['results']):
        tables['shortcut'].append(dict(i=i,**select(x,'level object compatible target_in_set reward errors total')))
    out.mkdir(exist_ok=False)
    for name,records in tables.items():
        write(out,name,records)
        print(name,len(records))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('storage',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--partial',action='store_true')
    a=p.parse_args()
    export(a.storage,a.out,a.partial)
