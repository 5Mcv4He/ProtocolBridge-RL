"""Rebuild small-model sensor examples from regraded trials and test whole-source isolation."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import read,digest,freeze,require
from . import sensor,portable,semantics as sem,short_runs,observations


def manifest():
    for p in sensor.design.objects():
        for k in sensor.design.STARTS:
            meta = sem.identity(p.spec(),portable.FILE,p.source(k),p.family,'sampled-control',p.name,p.level)
            yield dict(meta,partition='train',relation=k),p


def recheck(p,raw,local,prefix):
    local.write_bytes(raw.encode())
    r = sensor.Grade(p,prefix).evaluate(local,'terminal')
    require(r['source_sha256']==digest(local)==fingerprint(raw),'Unstable bytes')
    return r['reward'],r['category']


def verified(meta,p,draft,answer,codec,path,prefix):
    chat = portable.messages(p.spec(),portable.FILE,draft,answer)
    label = chat[-1]['content']
    diag = portable.compare(p,draft,label)
    require(diag['before'] and not diag['errors'] and recheck(p,label,path,prefix)[0]==1,
            'Invalid or vacuous target')
    return dict(sem.identify(meta,chat,codec),messages=chat,behavior=diag['behavior'],
                start_behavior=diag['start_behavior'],diagnosis=diag)


def controls(codec,prefix):
    frozen = list(manifest())
    with TemporaryDirectory() as tmp:
        for meta,p in frozen:
            draft = p.source(meta['relation'])
            result = verified(meta,p,draft,p.source('good'),codec,Path(tmp)/portable.FILE,prefix)
            yield dict(result,kind='engineered_control',joint='sensor')


def trials(index,pin,codec,prefix,anchors):
    from .sensor_entry import SENSOR
    rows,_ = observations.collect(SENSOR,3,index.parent,index,pin,set(),{})
    source = {(p.name,m['relation']):(m,p) for m,p in manifest()}
    canonical = {a['problem']:a for a in anchors}
    docs = {d['slot']['trial']:d for ref in read(index)
            for d in read(index.parent/ref['batch']/'records.jsonl')}
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/portable.FILE
        for r in rows:
            name = r['trial']
            meta,p = source[r['task'],r['origin']]
            d = docs.pop(name)
            base = canonical[meta['problem']]
            draft = p.source(meta['relation'])
            require(d['initial']=={'spec.md':p.spec(),portable.FILE:draft},'Unmatched start')
            row = dict(meta,trial=name,config=r['config'],level=p.level,joint='sensor',
                       submitted=r['submitted'],repair=r['repair'],tokens=r['tokens'],
                       reward=r['reward'],category=r['category'],input=base['input'],prompt=base['prompt'])
            if not r['submitted']:
                yield row
                continue
            answer = d['submission']
            require(fingerprint(answer)==r['source'] and
                    recheck(p,answer,path,prefix)==(r['reward'],r['category']),'Terminal drift')
            chat = portable.messages(p.spec(),portable.FILE,draft,answer)
            row.update(sem.identify(meta,chat,codec),delivery=r['source'])
            row['label_repeat'] = row['label']==base['label']
            if r['reward'] is not None:
                diag = portable.compare(p,draft,answer)
                require((diag['behavior']==base['behavior'])==(not diag['errors'])==(r['reward']==1),
                        'Disagreement on finite behavior')
                row.update(behavior=diag['behavior'],fixed=len(diag['fixed']),
                           regressed=len(diag['regressed']),diagnosis=diag)
                if r['reward']==1:
                    proof = verified(meta,p,draft,answer,codec,path,prefix)
                    require(proof['diagnosis']==diag,'Label drift')
                    row.update(messages=chat,kind='observed_solution')
            yield row
    require(not docs,'Orphan record')


def shortlist(rows,controls,protected,all_ids):
    # Use global source + panel exclusions even for rows whose short prompt differs.
    by_trial = {x['trial']:x for x in all_ids}
    require(len(by_trial)==len(all_ids),'Duplicate global identities')
    for r in rows:
        x = by_trial[r['trial']]
        for k in ('problem','input','prompt','initial','normalized','label','target','text_label','delivery'):
            require(x.get(k)==r.get(k),'Mismatched sample')
        r['joint'] = x['joint']
    owned = {r['joint'] for r in rows}
    require(len(owned)==1,'Inconsistent sensor linkage')
    keys = ('problem','initial','input','prompt','normalized','target','text_label','label','behavior','joint')
    external = [r for r in all_ids if r['study_role']=='standard' or r['trial'].startswith('compact-')]
    blocked = [dict(r,blocked=True) for r in protected+external]
    records = rows+[dict(r,joint=next(iter(owned))) for r in controls]+blocked
    # Every observed alternate and even unsuccessful answers can create a transitive bridge.
    linked = [dict(r,**{k:('absent',i) for k in keys if k not in r}) for i,r in enumerate(records)]
    reject = {r['problem'] for g in sem.groups(linked,keys) if any(d.get('blocked') for d in g) for r in g}
    selected = []
    for group in sem.groups([r for r in rows if 'messages' in r],keys[:-1]):
        safe = [r for r in group if r['problem'] not in reject and by_trial[r['trial']]['eligibility']
                and not by_trial[r['trial']]['panel_collision']]
        if safe:
            selected.append(min(safe,key=lambda r:(r['length'],r['trial'])))
    sem.isolate(selected+[dict(r,partition='exclude') for r in protected],strict=True)
    return selected


def build(index,pin,codec,prefix,ids,id_pin,out):
    require(digest(ids)==id_pin,'Changed identity ledger')
    anchors = list(controls(codec,prefix))
    rows = list(trials(index,pin,codec,prefix,anchors))
    chosen = shortlist(rows,anchors,portable.build(codec),list(read(ids)))
    out.mkdir(parents=True)
    picks = freeze(out/'review.jsonl',chosen)
    for r in rows:
        r.pop('messages',None)
    audit = freeze(out/'observations.jsonl',rows)
    def stats(group):
        return short_runs.report([dict(r,file=r.get('delivery')) if r['submitted'] else
                                  {k:v for k,v in r.items() if k!='file'} for r in group])
    axes = {k:{x:stats([r for r in rows if r[k]==x]) for x in sorted({r[k] for r in rows})}
            for k in ('level','source','relation')}
    return freeze(out/'summary.jsonl',[dict(index=pin,identities=id_pin,tokenizer=sem.VOCAB,
            template=sem.TEMPLATE,overall=stats(rows),by=axes,detail=audit,review=picks,candidates=len(chosen))])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    for name in ('index','identities','tokenizer','out'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--prefix',required=True,type=Path)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--identity-pin',required=True)
    a = parser.parse_args()
    print(build(a.index,a.sha256,sem.chatml(a.tokenizer),a.prefix,a.identities,a.identity_pin,a.out))
