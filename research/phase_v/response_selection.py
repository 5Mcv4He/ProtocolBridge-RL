"""Closed catalogue control with no access to the task identity or specification."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research.phase_iv6.coverage import freeze, require
from . import diagnostic, public_probe
from .response_gate import design, search


def library():
    # The controller knows one answer per possible goal. Every input sees the same library.
    jobs = list(design.objects())
    answers = [set(search.solutions(p)) for p in jobs]
    require(sum(map(len,answers))==len(set.union(*answers)), 'A program solves more than one rule')
    tagged, ordered = [], []
    for p in jobs:
        dest = ordered if p.base==design.design.READ else tagged
        dest.append(design.encode(search.solutions(p)[0]))
    return sorted(tagged,key=public_probe.pin), sorted(ordered,key=public_probe.pin)


def attempt(entry, prefix, split_invalid, *, choices=None, accepted=None):
    if choices is None:
        tagged, ordered = library()
    else:
        require(not split_invalid and accepted, 'Unsupported feedback strategy')
        tagged, ordered = choices, []
    queue = tagged + ordered
    decisions, events, prompts = [], [], []

    def send(step,body,timeout):
        nonlocal queue
        actions = []
        if step==1:
            prompts.append(diagnostic.v.api.digest(body))
            # Exercise the normal lifecycle while ignoring both read results.
            actions.extend([('read',dict(file='spec.md')),('read',dict(file='stimulus.json'))])
        else:
            result = json.loads(body['messages'][-1]['content'])
            status = result['status']
            require(status in {'PASS','FAIL','INVALID'} and result['source_sha256']==decisions[-1],
                    'Public grade missing or on a stale edit')
            events.append(status)
            if status=='PASS':
                return public_probe.scripted(step,[('submit',{})])
            if step==2 and split_invalid:
                queue = ordered.copy() if status=='INVALID' else tagged[1:]
        answer = queue.pop(0)
        decisions.append(public_probe.pin(answer))
        actions.extend([('edit',dict(file='stimulus.json',content=answer)),
                        ('test' if step<=3 else 'submit',{})])
        return public_probe.scripted(step,actions)

    with TemporaryDirectory() as tmp:
        r = diagnostic._run(entry,Path(tmp)/'run',send,prefix)
    require(r['submitted'] and r['tests']==len(events) and r['source']==decisions[-1]
            and r['server_models']==['offline-control'] and r['heldout']==r['reward'],
            'Unverified scripted submission')
    # Each shorter budget would submit its last choice unchanged. Confirm against
    # every accepted program, including equally short alternatives.
    solutions = accepted or {public_probe.pin(design.encode(w)) for w in search.solutions(entry[-1])}
    curve = [int(decisions[min(i,len(decisions)-1)] in solutions) for i in range(4)]
    require(curve[-1]==int(r['reward']==1) and
            all((s=='PASS')==bool(curve[i]) for i,s in enumerate(events)), 'Choice drift')
    return dict(config=r['config'],signal='status' if split_invalid else 'pass_only',
                prompt=prompts[0],edits=decisions,observations=events,success_by_budget=curve,
                terminal=r['reward'],heldout=r['heldout'])


def measure(prefix):
    entries = {k:e for k,e in diagnostic.register(responses=True).items() if e[0].stem=="responses"}
    rows = [attempt(e,prefix,mode) for mode in (False,True) for e in entries.values()]
    require(len({(r['prompt'],r['edits'][0]) for r in rows})==1, 'Condition-dependent initial choice')
    return rows


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    print(freeze(args.out,measure(args.prefix)))
