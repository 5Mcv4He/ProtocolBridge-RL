"""Do changed inputs produce new observations or distinguish new pairs of devices?"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME, read, sha, dump, require, verify
from research.cross_model_v1 import exchange
from task_families.diagnostics_v1 import bench, objects, generate, oracle
from task_families.diagnostics_v2 import pool as second
from task_families.diagnostics_v3 import pool as third

ROOT=HOME/'paired-study'
MATERIAL={'diagnostics-v1':generate, 'diagnostics-batch-v2':second,'diagnostics-batch-v3':third}


def definition(task):
    file=Path('tasks')/task['task_id']/'task.json'
    meta=read(file)
    rebuilt,files,_,plan=MATERIAL[meta['condition']].material(meta['base_task_id'],meta['goal'])
    require(meta==rebuilt and meta['task_id']==task['task_id'] and file.read_text()==files['task.json'],
            'Changed qualification')
    return plan['contract'],meta['goal'],{'spec.md':files['spec.md'],'tests.json':files['workspace/tests.json']}


def probe(c,goal,rows,role,compiler,runtime):
    models=objects.LEGAL+objects.controls(c)
    sequences=[objects.predict(c,rows,key) for key in models]
    score=oracle.score(c,goal,rows,sequences)
    sv=bench.render(c,rows,role)
    if compiler:
        with TemporaryDirectory() as tmp:
            (Path(tmp)/'bench.sv').write_bytes(sv)
            subprocess.run([*compiler,'-g2012','-s','tb','-o','test','bench.sv'],cwd=tmp,
                           timeout=20,check=True,capture_output=True)
            proc=subprocess.run([*runtime,'test'],cwd=tmp,timeout=10,check=True,capture_output=True,text=True)
            require(oracle.audit(c,goal,rows,proc.stdout)==score,'Unexpected hardware response')
    # Exclude the second legal implementation. A "detect" task asks only about pairs with the legal device.
    relevant=[(i,j) for i,j in combinations([0,*range(2,len(models))],2)
              if i==0 or goal=='isolate']
    covered=[f'{models[i]}/{models[j]}' for i,j in relevant if sequences[i]!=sequences[j]]
    return dict(bench=sha256(sv).hexdigest(),observable=exchange.digest(sequences),covered=covered,
                required=len(relevant),**score)


def analyze(row,compiler=None,runtime=None):
    info=exchange.analyze(row)
    c,goal,initial=definition(row['task'])
    require(initial==row['initial'],'Different visible inputs')
    require(goal in ('detect','isolate'),'Unsupported goal')
    content=initial['tests.json']
    raw=set()
    signals=set()
    obligations=set()
    previous=None
    events=[]
    def observe(index,receipt,role):
        nonlocal previous
        source=sha256(content.encode()).hexdigest()
        require(receipt['source_sha256']==source and receipt['evaluation_role']==role,'Wrong probe')
        item=dict(action=index,role=role,source=source)
        try:
            inputs=objects.parse(c,content.encode())
        except ValueError:
            require(receipt['category']=='invalid_submission' and receipt['reward'] is None,'Invalid file accepted')
            return dict(item,status='invalid')
        result=probe(c,goal,inputs,role,compiler,runtime)
        require(receipt['compile_exit']==receipt['simulation_exit']==0
                and all(receipt[k]==result[k] for k in ('reward','checked','verification_complete','category')),
                'Different hardware verdict')
        key=result['observable']
        separated=tuple(result['covered'])
        if source in raw:
            change='same_file'
        elif key in signals:
            change='same_outputs'
        elif separated in obligations:
            change='same_coverage'
        elif previous is None:
            change='first'
        else:
            change='new_coverage'
        delta={} if previous is None else dict(
            added=sorted(set(separated)-previous),lost=sorted(previous-set(separated)))
        if role=='public':
            raw.add(source)
            signals.add(key)
            obligations.add(separated)
            previous=set(separated)
        return dict(item,status=change,**delta,**result)
    for event in row['trace']:
        if not event['executed']:
            continue
        action=event['action']
        index=event['action_index']
        if action['tool']=='edit':
            content=action['content']
        elif action['tool']=='test':
            assessment=observe(index,row['public'][f'public-{index:02d}'],'public')
            events.append(dict(assessment,delivered=event['observation_delivered']))
    require(len(events)==len(row['public']),'Incomplete trace')
    if info['submitted']:
        require(content==row['submission'],'Submission drift')
        events.append(observe(None,row['terminal'],'terminal'))
    return dict(trial=info['trial'],task=info['task'],objective=goal,events=events)


def build(n,compiler=None,runtime=None):
    checkpoint=verify(ROOT,n)
    entries=[]
    counts={'public':Counter(),'terminal':Counter()}
    checks=0
    excluded=[]
    for key,item in checkpoint['results'].items():
        if not item['task'].startswith(('diag_detect_','diag_isolate_')):
            continue
        path=ROOT/'training'/(key+'.json')
        if not path.exists():
            require((ROOT/'interruptions'/(key+'.json')).is_file(),'Unknown trajectory')
            excluded.append(key)
            continue
        row=analyze(read(path),compiler,runtime)
        entries.append(dict(projection=sha(path),**row))
        for event in row['events']:
            counts[event['role']][event['status']]+=1
            checks+=event.get('checked',0)
    return dict(schema='diagnostic-search-v1',script=sha(__file__),checkpoint=sha(ROOT/f'inventory-{n:04d}.json'),
                counts=counts,checks=checks,excluded=excluded,records=entries)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('n',type=int)
    cli.add_argument('--simulate',action='store_true')
    args=cli.parse_args()
    output=ROOT/f'search-{args.n:04d}.json'
    current=build(args.n,['iverilog'],['vvp']) if args.simulate else build(args.n)
    require(read(output)==current,'Different observations')
    print(len(current['records']),current['checks'],current['counts'])
