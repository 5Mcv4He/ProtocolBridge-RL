"""Choose one representative per observable outcome. Keep the entire problem together."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest, freeze, read, require
from . import sample_entry, sample_language as lang

DATA = sample_entry.DATA
PIN = '4807c6443adbb97d80f801f36c97bd0103971f27862978975b62b279df1d0209'


def representatives(job, words):
    d = job.device
    groups = defaultdict(list)
    for w in words:
        # Keep the roles of golden variants and mutants ordered.
        wave = tuple(lang.design.observe(d,job.goal,out) for out in lang.design.run(d,w))
        groups[wave].append(w)
    for trace, members in sorted(groups.items()):
        word = min(members)
        label = tuple(lang.design.differences(d,job.goal,word))
        require(lang.design.accept(job.goal,label),'Invalid representative')
        yield dict(trace=fingerprint(repr(trace)),report=fingerprint(repr(label)),
                   word=fingerprint(repr(word)),multiplicity=len(members))


def portfolio(path=DATA/'language.jsonl'):
    require(digest(path)==PIN,'Changed program language')
    entries = {j.name:(i,s) for i,s,j in sample_entry.SCREENS.catalog()}
    for job, row in zip(lang.design.objects(),read(path),strict=True):
        item,slot = entries[job.name]
        words = lang.programs(job)
        require(lang.inventory(job,words)=={k:v for k,v in row.items() if k!='receipts'},
                'Unmatched observation space')
        require([info for info,_,_ in lang.batches(job,words)]==row['receipts'],
                'Material drift')
        chosen = list(representatives(job,words))
        require(len(chosen)==row['traces'] and len({r['report'] for r in chosen})==row['signatures']
                and sum(r['multiplicity'] for r in chosen)==row['words'],'Lost behavior')
        yield dict(config=item['config'], task=job.name, problem=slot['condition'],
                   family=job.family, representatives=chosen, split='engineering_controls_only')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    print(freeze(cli.parse_args().out,portfolio()))
