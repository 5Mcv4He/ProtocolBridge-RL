"""Compare the source-only policy with actual edits, including nulls and partial repairs."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import require,freeze
from . import blind_session as blind,consume,diversity,release,first_edit
from .snapshots import BOUNDARIES as V


def distance(p,text):
    if text is None:
        return None
    try:
        return tuple(x^y for x,y in zip(blind.cf.behavior(p,text),blind.cf.truth(p),strict=True))
    except blind.cf.design.d.logic.Invalid:
        return None


def regression(p,initial,observed):
    before,after = distance(p,initial),distance(p,observed)
    if before is None or after is None:
        return None
    def union(words):
        mask = 0
        for word in words:
            mask |= word
        return mask
    a,b = union(before),union(after)
    return dict(inputs=len(p.space.rows),before=a.bit_count(),after=b.bit_count(),
                fixed=(a&~b).bit_count(),introduced=(b&~a).bit_count())


def compare(p,script,observed):
    x,y = distance(p,script),distance(p,observed)
    return dict(bytes=script==observed,valid=y is not None,correct=y is not None and not any(y),
                same_behavior=x is not None and x==y)


def history(root,entries,policies):
    bank = {e[1]['config']:e for e in blind.short(entries)}
    cases = {}
    for r in policies:
        cid = r['config']
        require(cid in bank and cid not in cases,'Repeated or foreign policy')
        _,_,slot,p = bank[cid]
        start = p.source(slot['origin'])
        answers = blind.propose(start)
        require(r['candidates']==list(map(blind.pin,answers)) and
                r['initial']==slot['initial']==blind.pin(start),'Policy drift')
        selected = r['public'].index('PASS') if 'PASS' in r['public'] else 0
        require(selected==r['selected'] and blind.exact(p,answers[selected])==r['reward']
                and blind.exact(p,answers[0])==r['fixed'],'Selection drift')
        cases[cid] = answers[selected],p
    require(cases.keys()==bank.keys(),'Missing condition')
    wanted = {z['trial']:z for z in consume.rows(root,V.current,phase='V') if z.get('config') in bank}
    require(Counter(z['config'] for z in wanted.values())==Counter(dict.fromkeys(bank,3)),
            'Unexpected repetition')
    scope = dict(V.validate()[0]['scope'],manifest=V.manifest,
                 formal_index=release.FORMAL.relative_to(release.DATA),
                 extra_index=release.EXTRA.relative_to(release.DATA))
    for _,doc in diversity.documents(release.DATA,scope):
        slot = doc['slot']
        trial = slot['trial']
        if trial not in wanted:
            continue
        row = wanted.pop(trial)
        cid = row['config']
        text,p = cases[cid]
        initial = doc['initial']['target.sv']
        require(all(slot[k]==row[k]==bank[cid][2][k] for k in ('initial','spec','verifier')) and
                blind.pin(initial)==slot['initial'],'Unmatched dossier')
        first,_,tested = first_edit.first(doc)
        final = doc.get('submission')
        require((final is not None)==row['submitted'] and
                (final is None or blind.pin(final)==row['source']) and
                (None if final is None else blind.exact(p,final))==row['current_reward'],'Grade drift')
        yield dict(config=cid,trial=trial,first=compare(p,text,first),prior_test=tested,
                   final=compare(p,text,final),reward=row['current_reward'],submitted=row['submitted'],
                   change=regression(p,initial,final),source=row['source'],repair=row['current_repair'])
    require(not wanted,'Missing history')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('controls',type=Path)
    cli.add_argument('output',type=Path)
    args = cli.parse_args()
    freeze(args.output,history(args.root,blind.lab.register(short=True),consume.read(args.controls)))
