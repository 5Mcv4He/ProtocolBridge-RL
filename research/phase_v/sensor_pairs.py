"""Operator-only extraction of same-session public failures and their real replacements."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import require,freeze
from . import consume,portable,preservation,release,semantics as sem,sensor,transfer


def extract(root,prefix,codec):
    designs = {p.name:p for p in sensor.design.objects()}
    observations = consume.rows(root/'revised',release.CURRENT,phase='V',component='sensor')
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/portable.FILE
        for row in observations:
            if not row['current_repair'] or not row['eligibility']['outside_panels']:
                continue
            trial = row['trial']
            doc = release.trace(root,trial)['transcript']
            start,n = preservation.pair(doc)
            require(start and doc['trace'][n-1]['observation_delivered'],'Feedback not delivered')
            p = designs[row['task']]
            original = doc['initial']
            answer = doc['submission']
            require(row['current_reward']==1 and original['spec.md']==p.spec() and
                    original[portable.FILE]==p.source(row['origin']) and
                    fingerprint(answer)==row['source'],'Different trial')
            path.write_bytes(start.encode())
            negative = sensor.Grade(p,prefix).evaluate(path,'public')
            require(negative['reward']==0 and negative['source_sha256']==fingerprint(start),
                    'Public failure not reproducible')
            prior = sem.key('problem-v1',p.spec(),portable.FILE,original[portable.FILE])
            meta = sem.identity(p.spec(),portable.FILE,start,p.family,'sampled-control',p.name,p.level,[prior])
            require(transfer.recheck(p,answer,path,prefix)[0]==1,'Invalid submitted bytes')
            data = transfer.verified(meta,p,start,answer,codec,path,prefix)
            yield dict(data,trial=trial,joint=row['joint'],partition='train',public_action=n,
                       start_hash=fingerprint(start),delivery=row['source'],kind='observed_repair')


def build(root,prefix,tokenizer,identities,out):
    codec = sem.chatml(tokenizer)
    report = consume.single(consume.authenticated(release.DATA/'results/diversity.jsonl',
                            '615565bdc93c3a86f780122d30296f0245b367e40f13b5da42a45354857ef383'))
    require(report['root']==release.CURRENT,'Unrelated token audit')
    ids = list(consume.authenticated(identities,report['identities']))
    all_rows = list(extract(root,prefix,codec))
    blocked = [dict(x,partition='excluded') for x in portable.build(codec)]
    sem.isolate(all_rows+blocked,strict=True)
    # A public intermediate input can introduce a new collision even if its
    # original configuration passed screening. Test the full graph again.
    keys = ('problem','initial','normalized','input','prompt','target','label','text_label','joint')
    records = [dict(x,exclude=x['study_role']=='standard' or x['trial'].startswith('compact-'))
               for x in ids]+[dict(x,exclude=True) for x in blocked]+[dict(x,pair=True) for x in all_rows]
    complete = [dict(x,**{k:('absent',i) for k in keys if not x.get(k)}) for i,x in enumerate(records)]
    collides = {x['trial'] for group in sem.groups(complete,keys) if any(y.get('exclude') for y in group)
                for x in group if x.get('pair')}
    samples = [x for x in all_rows if x['trial'] not in collides]
    reps = [min(g,key=lambda x:(x['length'],x['trial'])) for g in
            sem.groups(samples,('problem','normalized','input','prompt','target','label','text_label','behavior'))]
    out.mkdir(parents=True)
    diagnostics = [dict(trial=x['trial'],**x.pop('diagnosis')) for x in all_rows]
    return freeze(out/'summary.jsonl',[dict(root=release.CURRENT,tokenizer=sem.VOCAB,template=sem.TEMPLATE,
            eligible=len(all_rows),blocked=sorted(collides),distinct={k:len({r[k] for r in samples})
            for k in ('problem','start_behavior','input','contract','prompt','delivery','label','behavior','joint')},
            representative_count=len(reps),pairs=freeze(out/'pairs.jsonl',samples),
            operator=freeze(out/'diagnostics.jsonl',diagnostics),review=freeze(out/'review.jsonl',reps))])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    for key in ('root','tokenizer','identities','out'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--prefix',required=True,type=Path)
    args = parser.parse_args()
    print(build(args.root,args.prefix,args.tokenizer,args.identities,args.out))
