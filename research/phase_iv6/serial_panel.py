"""Verify industrial controls, replay the serial observation study and link every parent."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv.delivery import configuration
from research.phase_iii.challenges import observation
from . import baseline, observers, stability
from .coverage import ROOT, digest, read, require, freeze

VCS = ROOT/'observers-vcs.jsonl'
VCS_PIN = '667a24d549a58b284e5e35b1da3dbec729723becae13996cea602ca5dd7eee47'
PANEL = ROOT/'serial-panel'
PIN = 'bb224b107a8573f6948d21cefea344038a603da753f40e8f50ccdef3f69b0c09'


def controls():
    require(digest(VCS)==VCS_PIN,'Changed observation receipt')
    logs = {r['title']:r for r in read(VCS)}
    require(len(logs)==27,'Incomplete control set')
    for (meta,_,src),r in zip(observers.examples(),read(observers.OPEN),strict=True):
        if meta['role']!='terminal':
            continue
        log = logs.pop(meta['task']+'-'+meta['control'])
        require(all(meta[k]==log[k] for k in ('bench','vectors'))
                and observers.fingerprint(src)==log['source'] and observation(r)==log['observation']
                and min(log['compile_seconds'],log['run_seconds'])>0,'Industrial control mismatch')
    require(not logs,'Surplus controls')


def schedule():
    bank = list(observers.catalog())
    for i in range(1,4):
        entries = []
        for s,_,_,p in bank:
            slot = dict(s,trial=f'events46-{i}-{p.name}-{s["origin"]}')
            item = dict(runtime='direct',family=p.family,activity=p.activity,file='target.sv',
                        config=configuration(slot,'target.sv'))
            entries.append((item,slot))
        if i==1:
            yield 'events46-pilot',[e for e in entries if e[1]['origin']=='design']
            entries = [e for e in entries if e[1]['origin']!='design']
        yield f'events46-repeat-{i}',entries if i!=2 else entries[::-1]


def records(root,pin,seen):
    index = root/'index.jsonl'
    require(digest(index)==pin,'Wrong observation index')
    controls()
    for entry,(name,cells) in zip(read(index),schedule(),strict=True):
        require(entry['batch']==name,'Wrong sequence')
        outcomes,_ = baseline.verify_batch(root,entry,cells,seen)
        for r,d in zip(outcomes,read(root/name/'records.jsonl'),strict=True):
            yield name,r,d


def rows(old,seen):
    targets = {p.name:p for p in observers.design.targets()}
    for name,r,d in records(PANEL,PIN,seen):
        p = targets[r['task']]
        parents = sorted(key for key,t in old.items() if t['phase']=='primary' and t['task']==p.parent)
        require(len(parents)==6 and all(old[k]['family']==p.family for k in parents),'Lost parent')
        parent = old[parents[0]]
        usage = [r['disposition']]+(['retested_repair'] if r['repair'] else [])
        row = dict(r,phase='IV.6',cohort=name,status='followup',arm=d['slot']['arm'],
                   study_role='serial_observation',reference_trial=parents[0],usage=usage,exclude=[],
                   domain=parent['domain'],base=p.parent,engineering_object=p.parent,role='observer',
                   capability={'ack_window':'ACK stability and deadline','swd_score':'turnaround and snapshot',
                               'rffe_return':'addressed readback and parity'}[p.name],
                   complexity=['decoded_requests','sampled_alarm'])
        link = dict(task=r['task'],keep_together=parent['inherited'],file=r['file'])
        full = dict(row,trace=d['trace'],submission=d.get('submission'))
        yield row,(link,full,'followup',d['initial'],set(parents))


def regrade(doc,r,prefix):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root/'target.sv'
        path.write_bytes(doc['submission'].encode())
        require(digest(path)==r['source'],'Submission drift')
        _,_,g,replay = observers.materialize(doc['slot'],root/'start',prefix)
        result = g.grade(path,root/'terminal','terminal')
        require(result==replay(g,root/'terminal','terminal',r['source'])
                and all(result[k]==r[k] for k in ('reward','category')),'Changed terminal judgment')


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--regrade',action='store_true')
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    data = []
    groups = defaultdict(list)
    for _,r,d in records(PANEL,PIN,set()):
        if args.regrade and r['submitted']:
            regrade(d,r,args.prefix)
        groups[r['origin']].append(r)
        data.append(r)
    print(stability.rates(data))
    freeze(args.destination,[dict(origin=k,**stability.rates(g)) for k,g in groups.items()])
