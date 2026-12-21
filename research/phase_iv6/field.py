"""Replay industrial renewals, linking the legacy task without pooling runtime versions."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import json
from research.phase_iv.delivery import configuration
from . import activities, baseline, finite, material, retirement, stability
from .coverage import ROOT, digest, freeze, read, require


def batches(cases):
    starts = list(finite.slots(cases))
    pilot = {'accumulator_wrap_repair_v1','fifo_checker_d2_v1','bitfold_cell_budget_v1','uart_tx_8n1_v1'}
    for n in (1,2):
        slots = [s for s in starts if s['trial'].startswith(f'finite46-{n}-')]
        if n==1:
            yield 'finite-pilot',[s for s in slots if s['task'] in pilot]
            slots = [s for s in slots if s['task'] not in pilot]
        for i in range(0,len(slots),4):
            yield f'finite-w{n}-{i//4:02d}',slots[i:i+4]


def plan(cases,history):
    previous = defaultdict(list)
    for row in history:
        if row['phase']=='primary' and row['provider']=='deepseek' and row['config'] in cases:
            previous[row['config']].append(row)
    require(set(previous)==set(cases),'Missing legacy condition')
    kinds = {x['kind'] for x in cases.values()}
    require(len(kinds)==1 or kinds=={'activity','generated'},'Expected a single enrollment rule')
    schedule = (retirement.batches if len(kinds)==2 else
                {'finite':batches,'activity':activities.batches,'generated':material.batches}[kinds.pop()])
    for name,group in schedule(cases):
        cells = []
        for slot in group:
            key = slot['condition']
            case = cases[key]
            old = previous[key]
            require(len(old)==3 and len({x['trial'] for x in old})==3,'Missing historical trial')
            for x in old:
                require(x['status']!='paused' and x['file']==case['file'] and x['family']==case['family']
                        and x['limits']==dict(actions=20,requests=20,tests=case['public_tests'],output_per_response=7000,
                                              solve_seconds=900)
                        and all(x[k]==slot[k] for k in ('spec','task','initial','verifier','origin'))
                        and (x['feedback']==slot['feedback'] or
                             (not x['reviewed'] and x['feedback'] is None and x['reward'] is None)),
                        'Initial condition or verifier changed')
            item = dict(file=case['file'],config=configuration(slot,case['file']),
                        family=case['family'],activity=case['goal'],runtime='direct')
            cells.append((item,slot))
        yield name,cells


def rows(root,index,pin,seen,old):
    require(digest(index)==pin,'Changed field receipts')
    entries = list(read(index))
    require(entries,'Empty field evidence')
    head = entries[0]['batch'].split('-')[0]
    sources = dict(site=retirement.cases,activity=activities.cases,finite=lambda:finite.controls()[0],material=material.cases)
    require(head in sources,'Unknown field cohort')
    cases = sources[head]()
    schedule = list(plan(cases,old.values()))
    require(0<len(entries)<=len(schedule),'Unexpected number of batches')
    for (name,cells),receipt in zip(schedule,entries):
        stops = []
        if name in ('material-w1-01','site-w1-04'):
            from .field_stop import split
            cells,incident = split(root,cells,seen)
            stops.append(incident)
            name += 'b'
        require(receipt['batch']==name,'Missing or repeated field group')
        records,_ = baseline.verify_batch(root,receipt,cells,seen)
        for r,doc in stops+list(zip(records,read(root/name/'records.jsonl'),strict=True)):
            require(not r['public_gap'],'Undiagnosed public pass')
            parents = sorted(x['trial'] for x in old.values()
                             if x['phase']=='primary' and x['provider']=='deepseek'
                             and x['config']==r['condition'])
            # Interrupted historical requests need not contain a feedback label.
            # Keep them as ancestors but use a fully observed origin for comparison.
            parents.sort(key=lambda t: not old[t]['reviewed'])
            base = old[parents[0]]
            require(base['feedback']==r['feedback'],'No compatible feedback observation')
            info = {k:base[k] for k in ('base','domain','role','capability','complexity')}
            info['engineering_object'] = base.get('engineering_object') or base['base']
            # A concrete goal such as odd parity is not an engineering activity.
            row = dict(r,**info,activity=base['activity'],engineering_goal=r['activity'],phase='IV.6',cohort=name,status='followup',arm=doc['slot']['arm'],
                       study_role='field_calibration',reference_trial=parents[0],
                       usage=[r['disposition']]+(['retested_repair'] if r['repair'] else []),
                       exclude=[] if r['reviewed'] else [r['category']])
            link = dict(task=r['task'],keep_together=base['inherited'],file=r['file'])
            full = dict(row,trace=doc['trace'],submission=doc.get('submission'))
            yield row,(link,full,'followup',doc['initial'],set(parents))


def report(records,history):
    # Three historical DeepSeek starts per task. Do not reuse the Qwen arm,
    # pool across service dates, or project two additional trials as pass@5.
    paired = []
    for k in sorted({r['condition'] for r in records}):
        old = [x for x in history if x.get('config')==k and x['phase']=='primary' and x['provider']=='deepseek']
        new = [x for x in records if x['condition']==k]
        paired.append(dict(condition=k,task=new[0]['task'],activity=new[0]['activity'],
                           historical=stability.rates(old),current=stability.rates(new)))
    return dict(total=stability.rates(records),repeats=stability.repeats(records),by_task=paired,
                completed_repeats=stability.repeats([r for r in records if r['reviewed']]),
                activities={k:stability.rates([r for r in records if r['activity']==k])
                            for k in sorted({r['activity'] for r in records})})


# Count only log-backed invocations. A verifier receipt may also record a local
# rejection before any EDA process. The reserved path is excluded throughout.
TOOLS = {'compile':'VCS','simulation':'VCS','synthesis':'DC','dc':'DC','pt':'PrimeTime',
         'formal':'Formality','independent_reference':'Formality','own_netlist':'Formality'}


def jobs(root,index,pin,path,job_pin):
    require(digest(index)==pin and digest(path)==job_pin,'Changed field evidence')
    evidence = iter(enumerate(read(path)))
    for batch in read(index):
        name = batch['batch']
        seal = root/name/'seal.json'
        require(digest(seal)==batch['seal'] and
                digest(root/name/'records.jsonl')==json.loads(seal.read_text())['evidence'],
                'Unbound industrial observations')
        if name=='material-w1-01b':
            from .field_stop import public_job
            yield 0,public_job(root),['compile','simulation']
        if name=='site-w1-04b':
            from .field_stop import site_job
            yield 0,site_job(root),['compile']
        for doc in read(root/name/'records.jsonl'):
            slot = doc['slot']
            events = dict(doc['public'])
            if doc['audit']['submitted']:
                events['terminal'] = doc['terminal']
            for phase,event in sorted(events.items()):
                i,item = next(evidence,(-1,{}))
                role = 'terminal' if phase=='terminal' else 'public'
                require(i>=0 and item['trial']==slot['trial'] and item['task']==slot['task']
                        and item['receipt']==doc['seal'] and item['phase']==phase
                        and item['role']==role==event['evaluation_role']
                        and item['category']==event['category'] and item['reward']==event['reward']
                        and item['source']==event['source_sha256']
                        and doc['times'][phase]==dict(role=role,seconds=item['seconds'])
                        and item['seconds']>0 and len(item['seal'])==64,'Wrong evaluator receipt')
                stages = []
                for log in item['logs']:
                    stage = log['stage']
                    if name.startswith('material-') and stage.startswith('sim-'):
                        stage = 'simulation'
                    require(stage in TOOLS and len(log['sha'])==64,'Unknown execution log')
                    stages.append(stage)
                require(stages or item['reward'] is None,'Binary verdict without supporting logs')
                yield i,item,stages
    require(next(evidence,None) is None,'Surplus job')


def industrial(root,index,pin,path,job_pin):
    for i,item,stages in jobs(root,index,pin,path,job_pin):
        for tool in sorted({TOOLS[stage] for stage in stages}):
            yield item['trial'],dict(tool=tool,stage='live '+item['role'],phase=item['phase'],
                                     source=item['source'],file=item.get("evidence_file",path.name),index=i,
                                     logs=[stage for stage in stages if TOOLS[stage]==tool])


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    for arg in ('history','root','index','destination'):
        p.add_argument(arg,type=Path)
    p.add_argument('--sha256',required=True)
    p.add_argument('--jobs',nargs=2,metavar=('JSONL','SHA256'))
    a = p.parse_args()
    require(digest(a.history)==json.loads((ROOT/'intake.json').read_text())['history'],'Wrong ledger')
    history = {r['trial']:r for r in read(a.history)}
    records = [r for r,_ in rows(a.root,a.index,a.sha256,set(),history)]
    summary = report(records,history.values())
    if a.jobs:
        from collections import Counter
        events = list(jobs(a.root,a.index,a.sha256,Path(a.jobs[0]),a.jobs[1]))
        summary['industrial'] = dict(digest=a.jobs[1],roles=Counter(j['role'] for _,j,_ in events),
            logs=Counter(k for _,_,stages in events for k in stages),
            missing_duration=sum(j['seconds'] is None for _,j,_ in events),
            undelivered=sum(j.get('delivered') is False for _,j,_ in events),
            no_log=Counter(j['category'] for _,j,stages in events if not stages),
            terminal_trials=len({j['trial'] for _,j,stages in events if stages and j['role']=='terminal'}),
            terminal_artifacts=len({j['source'] for _,j,stages in events if stages and j['role']=='terminal'}))
    a.destination.mkdir()
    ledger = freeze(a.destination/'results.jsonl',records)
    freeze(a.destination/'report.jsonl',[dict(summary,ledger=ledger,receipts=a.sha256)])
    print(summary['total'])
