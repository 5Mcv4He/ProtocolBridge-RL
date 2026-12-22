"""Measure the contribution of public testing under a fixed specification-blind policy."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,require,digest
from verification_components.rtl_interface_v1.ports import strip_comments
from . import catalog,release,consume,clocked_entry,stream_entry,stream_audit,semantics
from .channels import v
from .rule_pairs import fingerprint


def interface(text):
    # Only declaration tokens, not file names, task keys, source comments or spec.
    raw = strip_comments(text).partition(';')[0]
    return tuple(re.findall(r'\w+|[^\w\s]',raw))


def archive():
    count = 0
    for kind in ('calibration','development'):
        for path in sorted((release.DATA/kind).glob('*/records.jsonl')):
            if path.parent.name.split('-')[0] not in catalog.CLOCKED:
                continue
            require(digest(path)==v.read(path.parent/'seal.json')['evidence'],'Changed archive')
            for doc in consume.read(path):
                trial = doc['slot']['trial']
                if trial.split('-')[-2]=='round4':
                    continue
                count += 1
                text = doc.get('submission')
                if text and any(r['evaluation_role']=='public' and r['reward']==1
                                and r['source_sha256']==fingerprint(text) for r in doc['public'].values()):
                    yield trial,text
    require(count==1860,'Changed donor population')


def library(items):
    counts = defaultdict(Counter)
    provenance = defaultdict(list)
    for trial,text in items:
        counts[interface(text)][text] += 1
        provenance[fingerprint(text)].append(trial)
    return {key:sorted(candidates,key=lambda t:(-candidates[t],fingerprint(t)))[:3]
            for key,candidates in counts.items()},provenance


def variants(text):
    """Use only the visible starter and two more syntax rewrites."""
    base = stream_audit.blind(text)
    yield base
    if 'logic [1:0] owed, held;' in base:
        yield base.replace('|| (sent == owed)',"|| (1'b0)")
        yield base.replace('rst ? 0 : (ready & owed);','rst ? 0 : ((ready & owed) == owed ? owed : 0);')
    else:
        yield base.replace("valid == 3 ? 2'b01", "valid == 3 ? 2'b10")
        yield base.replace("valid == 3 ? 2'b01", 'valid == 3 ? ~recent')


def select(handle,propose,budget):
    # Session requires reading both files. Discard the spec and all other metadata.
    handle(dict(tool='read',file='spec.md'))
    start = handle(dict(tool='read',file='target.sv'))['content']
    choices = list(propose(start))
    if not choices:
        choices = [start]
    require(1<=len(choices)<=3 and len(set(choices))==len(choices),'Bad candidate set')
    public = []
    candidate = choices[0]
    for i,text in enumerate(choices[:budget]):
        require(handle(dict(tool='edit',content=text))['status']=='EDITED','Cannot apply patch')
        status = handle(dict(tool='test'))['status']
        require(status in ('PASS','FAIL','INVALID'),'Public test interrupted')
        public.append(status)
        if status=='PASS':
            candidate = text
            break
    if not public or public[-1]!='PASS':
        require(handle(dict(tool='edit',content=candidate))['status']=='EDITED','Cannot restore first choice')
    require(handle(dict(tool='submit'))['status']=='SUBMITTED','Did not submit')
    return [fingerprint(t) for t in choices],public,fingerprint(candidate)


def run_one(bank,item,slot,prefix,propose,budget):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        meta,files,grade,_ = bank.bind(slot,work/'start',prefix)
        supported = slot['feedback']=='category' or slot['feedback'].startswith('common-public-v1-')
        require(supported and slot['limits']['tests']>=budget,'Unsupported policy')
        env = v.start(work,meta,files,grade.grade,v.Limits(**slot['limits']))
        choices,public,answer = select(env.handle,propose,budget)
        verdict = env.finalize(True)
        require(answer==verdict['source_sha256'] and env.tests==len(public) and
                verdict['reward'] in (0,1,None),'Dispatch mismatch')
        return dict(candidates=choices,tests=public,answer=answer,actions=env.actions,
                    reward=verdict['reward'],category=verdict['category'])


def run(prefix):
    bank = clocked_entry.qualified()
    db,donors = library(archive())
    for entry in (bank,stream_entry.STREAMS):
        for item,slot,params in entry.catalog():
            if entry is bank:
                pair = params[-1][0]
                key = semantics.key(pair['problems'])
                propose = lambda text: db.get(interface(text),[])
            else:
                if slot['origin'] not in ('scaffold','shared','rewrite','compound'):
                    continue
                key = semantics.key(params.family,params.observer,slot['origin'])
                propose = variants
            first,adaptive = [run_one(entry,item,slot,prefix,propose,b) for b in (0,3)]
            require(first['candidates']==adaptive['candidates'],'Oracle influenced ranking')
            yield dict(problem=item['key'],config=item['config'],group=key,family=item['family'],
                       source='archive' if entry is bank else 'grammar',start=slot['origin'],
                       initial=slot['initial'],donors=[donors.get(t,[]) for t in first['candidates']],
                       first=first,adaptive=adaptive)


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r['group']].append(r)
    for group in groups.values():
        require(len(group)==(2 if group[0]['source']=='archive' else 3)
                and len({x['initial'] for x in group})==len({tuple(x['first']['candidates']) for x in group})==1
                and sum(x['first']['reward']==1 for x in group)<=1,'Unpaired or inconsistent score')
    return dict(n=len(rows),groups=len(groups),no_donor=sum(not any(r['donors']) for r in rows),
                tests=sum(len(r['adaptive']['tests']) for r in rows),
                public_false=sum('PASS' in r['adaptive']['tests'] and r['adaptive']['reward']==0 for r in rows),
                **{k:dict(success=sum(r[k]['reward']==1 for r in rows),null=sum(r[k]['reward'] is None for r in rows),
                          all_correct=sum(all(x[k]['reward']==1 for x in group) for group in groups.values()))
                   for k in ('first','adaptive')})


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    results = list(run(args.prefix))
    for kind in ('archive','grammar'):
        print(kind,summarize([r for r in results if r['source']==kind]))
    print(freeze(args.out,results))
