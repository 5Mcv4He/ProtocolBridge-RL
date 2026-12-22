"""Check the previous review pool for answer reuse in both directions. No admission changes."""
from argparse import ArgumentParser
import json
from collections import defaultdict
from pathlib import Path

from research.phase_iv6.coverage import freeze, require
from . import clock_wave as wave, snapshots, containment, diversity, policy_audit


def scan(folder, refs, prior, codec):
    older = snapshots.CHANNELS
    meta = wave.consume.single(wave.consume.authenticated(older.directory/'diversity.jsonl',
           '9ba72559e79ed92487a0f894451e1dd235c70f60f3855b1283c9d9271f576b2c'))
    eligible = {r['trial']:r for r in wave.consume.authenticated(prior,meta['identities'])
                if r['eligibility'] and not r['panel_collision']}
    old = older.validate()[0]
    scope = dict(old['scope'],manifest=older.development.name,
                 formal_index=snapshots.release.FORMAL.relative_to(wave.release.DATA),
                 extra_index=snapshots.release.EXTRA.relative_to(wave.release.DATA))
    encode = wave.sem.chatml(codec)
    def collect(docs):
        result = {}
        for doc in docs:
            trial = doc['slot']['trial']
            init = doc['initial']
            file, = init.keys()-{'spec.md'}
            chat = policy_audit.messages(init['spec.md'],file,init[file],doc.get('submission',''))
            prompt,answer,key = containment.fields(chat,encode)
            require(trial not in result, 'Repeated trial')
            if trial in eligible:
                require(key==eligible[trial]['label'] and wave.sem.key(prompt)==eligible[trial]['prompt'],
                        'Token mismatch')
            result[trial] = (prompt,answer,wave.sem.normal(chat[1]['content']),chat[2]['content'])
        return result
    archived = collect(d for _,d in diversity.documents(wave.release.DATA,scope)
                       if d['slot']['trial'] in eligible)
    def verified():
        for ref in refs:
            path = folder/ref['batch']
            require(wave.digest(path/'seal.json')==ref['seal'], 'Changed batch')
            evidence = json.loads((path/'seal.json').read_bytes())['evidence']
            yield from wave.consume.authenticated(path/'records.jsonl',evidence)
    current = collect(verified())
    require(archived.keys()==eligible.keys() and len(archived)==62 and len(current)==366
            and not archived.keys() & current.keys(), 'Unexpected pool')
    def edges(left,right):
        labels = {t:r[1] for t,r in left.items()}
        prompts = {t:r[0] for t,r in right.items()}
        matches = defaultdict(set)
        for pair in containment.matches(labels,prompts):
            matches[pair].add('tokens')
        for t,(_,a,_,text) in left.items():
            if not a:
                continue
            normal = wave.sem.normal(text)
            for u,(_,b,p,target) in right.items():
                if normal and normal in p:
                    matches[t,u].add('text')
                if a==b:
                    matches[t,u].add('label')
                if normal==wave.sem.normal(target):
                    matches[t,u].add('normalized')
        return [dict(owner=t,reader=u,matches=sorted(v)) for (t,u),v in sorted(matches.items())]
    return dict(candidates=len(archived),diagnostic=len(current),
                old_in_new=edges(archived,current),new_in_old=edges(current,archived))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for arg in ('prior','codec','out'):
        cli.add_argument(arg,type=Path)
    a = cli.parse_args()
    from .clock_release import refs
    print(freeze(a.out,[scan(wave.DATA/'sessions',refs(),a.prior,a.codec)]))
