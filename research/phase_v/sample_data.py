"""Pre-sampling identities and answer overlap. Reference data never enters the agent request."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from research.phase_iv6.coverage import freeze, require
from . import consume, policy_audit, semantics
from .sample_entry import DEVICES, SCREENS
from .screen_gate import design

HISTORY = '53fb99a73d1295feb95b8fc357c1f20161793d42b4d1a5a00068e70004278ceb'
INCREMENT = '931304978d72bc780dd199671200296659204bc4991b72edec3bd3350aafa431'
FIELDS = ('problem','normalized','spec','initial','input','prompt','label','text_label','target')


def reference(job):
    if not isinstance(job,design.Job):
        return job.source('primary')
    words = design.shortest(job.device,job.goal)[0]
    return json.dumps([words,design.differences(job.device,job.goal,words)])+'\n'


def controls(encode):
    for bank in (DEVICES, SCREENS):
        for item,slot,job in bank.catalog():
            file = item['file']
            start = job.source(slot['origin'])
            answer = reference(job)
            meta = semantics.identity(job.spec(),file,start,job.family,bank.stem,job.name,item['activity'])
            chat = policy_audit.messages(job.spec(),file,start,answer)
            ids = semantics.identify(meta,chat,encode)
            yield dict(ids, config=item['config'], origin=slot['origin'], partition=item['partition'])


def summary(rows, old):
    require(len(rows)==len({x['problem'] for x in rows})==78,'Control identity drift')
    fields = {}
    for k in FIELDS:
        own = {r[k] for r in rows}
        prior = {r[k] for r in old if k in r}
        fields[k] = dict(distinct=len(own),overlap=len(own & prior))
    # Reading only the starter permits a lookup by initial hash in a known library.
    # Each ambiguous pair has incompatible output requirements, even on a common input.
    group = Counter(r['initial'] for r in rows)
    require(set(group.values())<={1,2},
            'Unexpected initial collisions')
    by_origin = {}
    for origin in sorted({x['origin'] for x in rows}):
        subset = [x for x in rows if x['origin']==origin]
        by_origin[origin] = dict(rows=len(subset), unique=sum(group[x['initial']]==1 for x in subset),
                                targets=len({x['label'] for x in subset}),
                                longest=max(x['length'] for x in subset),
                                label_tokens=sum(x['answer'] for x in subset))
    return dict(identities=fields, by_origin=by_origin, prior=len(old), configs=len(rows),
                distinct_answer_tokens=sum({r['label']:r['answer'] for r in rows}.values()),
                eligible=0, roles=Counter(x['objective'] for x in rows))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for arg in ('codec','old','increment','out'):
        cli.add_argument(arg,type=Path)
    a = cli.parse_args()
    old = [*consume.authenticated(a.old,HISTORY), *consume.authenticated(a.increment,INCREMENT)]
    rows = list(controls(semantics.chatml(a.codec)))
    a.out.mkdir(parents=True)
    pin = freeze(a.out/'identities.jsonl',rows)
    print(freeze(a.out/'summary.jsonl',[dict(summary(rows,old),pin=pin)]))
