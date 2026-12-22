"""Create short repair exercises from verified sensor mistakes. No new model calls."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research.phase_iv6.coverage import freeze,require,digest
from research.phase_ii.audit import fingerprint
from . import consume,portable,semantics as sem,sensor,transfer,suite

INDEX = suite.ROOT/'development/sensor-4.jsonl'
PIN = '3e73629b717ab195e30171a4ce2d28e0fa265a8b4d290ae5f38285195302dae3'


def examples():
    """A failed submission is the new starting file. Never include hidden diagnostics."""
    from .sensor_entry import SENSOR
    SENSOR.audit()
    enrolled = {s['condition']:(s,p) for i,s,p in SENSOR.catalog()}
    seen = set()
    for b in consume.authenticated(INDEX,PIN):
        root = INDEX.parent/b['batch']
        require(digest(root/'seal.json')==b['seal'],'Changed seal')
        seal = json.loads((root/'seal.json').read_bytes())
        for doc in consume.authenticated(root/'records.jsonl',seal['evidence']):
            if doc['audit']['reward']!=0:
                continue
            slot = doc['slot']
            t = slot['trial']
            s,p = enrolled[slot['condition']]
            raw = doc['submission']
            require(t not in seen and slot==dict(s,trial=t) and fingerprint(raw)==doc['audit']['source']
                    and p.spec()==doc['initial']['spec.md'],'Unbound failure')
            seen.add(t)
            parent = sem.key('problem-v1',p.spec(),portable.FILE,doc['initial'][portable.FILE])
            meta = sem.identity(p.spec(),portable.FILE,raw,p.family,'sampled-control',p.name,p.level,[parent])
            yield dict(meta,parent_trial=t,parent_delivery=fingerprint(raw),partition='research',
                       kind='observed_failure_engineered_repair'),p,raw


def grade(problem,path,prefix=None,diagnose=False):
    matches = [(p,src) for r,p,src in examples() if r['problem']==problem]
    require(len(set(matches))==1,'Unknown or ambiguous problem')
    p,start = matches[0]
    pin = digest(path)
    result = sensor.Grade(p,prefix).evaluate(path,'terminal')
    require(pin==digest(path)==result['source_sha256'],'Artifact drift')
    row = dict(problem=problem,delivery=pin,reward=result['reward'],category=result['category'])
    if diagnose and row['reward'] is not None:
        detail = portable.compare(p,start,path.read_bytes().decode())
        require(digest(path)==pin and (not detail['errors'])==(row['reward']==1),'Behavior drift')
        row.update(inputs=p.inputs,diagnosis=detail)
    return row


def build(codec,prefix,out):
    cases = list(examples())
    require(len(cases)==20,'Incomplete sensor failures')
    prompts,labels,checks = [],[],[]
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/portable.FILE
        for r,p,src in cases:
            require(transfer.recheck(p,src,path,prefix)[0]==0,'Wrong start')
            # The repair is an authored positive control, not a second attempt by the model.
            x = transfer.verified(r,p,src,p.source('good'),codec,path,prefix)
            prompts.append(dict(r,messages=x['messages'][:2],input=x['input'],prompt=x['prompt']))
            checks.append(dict(problem=x['problem'],parent_trial=r['parent_trial'],inputs=p.inputs,
                               **x.pop('diagnosis')))
            labels.append(x)
    # Keep even different implementations of a failure together; the entire
    # sensor population shares provenance with the observed-solution export.
    representatives = [min(group,key=lambda x:(x['length'],x['parent_trial']))
                       for group in sem.groups(labels,('start_behavior','problem','prompt'))]
    out.mkdir(parents=True)
    return freeze(out/'summary.jsonl',[dict(source=PIN,tokenizer=sem.VOCAB,template=sem.TEMPLATE,
            records=len(labels),by_contract=Counter(r['contract'] for r in labels),
            distinct={k:len({r[k] for r in labels}) for k in
                      ('contract','problem','initial','input','prompt','start_behavior','behavior','label')},
            representative_count=len(representatives),prompts=freeze(out/'prompts.jsonl',prompts),
            operator=freeze(out/'diagnostics.jsonl',checks),examples=freeze(out/'examples.jsonl',representatives))])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('tokenizer',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path)
    a = cli.parse_args()
    print(build(sem.chatml(a.tokenizer),a.prefix,a.out))
