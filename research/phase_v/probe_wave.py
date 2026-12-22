"""Registered comparisons of fixed versus empty stimuli and policies."""
from collections import defaultdict
import json
from research.phase_iv6.coverage import require
from . import diagnostic, semantics


def index():
    tasks = {}
    for panel in ('adaptive','responses','stereo','search'):
        for key,entry in diagnostic.register(**{panel:True}).items():
            require(key not in tasks,'Repeated configuration')
            tasks[key] = entry
    return tasks


def schedule(entries):
    groups = defaultdict(list)
    for bank,item,s,p in entries.values():
        groups[bank.stem,p.name].append((bank,item,s))
    require(len(groups)==43,'Probe coverage changed')
    for wave in range(1,4):
        for n,key in enumerate(sorted(groups,key=lambda k:semantics.key('probes',wave,k))):
            arms = sorted(groups[key],key=lambda t:t[2]['origin'],reverse=bool((n+wave)%2))
            require(len(arms)==2 and arms[0][2]['initial']!=arms[1][2]['initial'] and
                    {s['origin'] for _,_,s in arms}=={'blank','fixed' if key[0]=='adaptive' else 'debug'}
                    and all(len({str(s[f]) for _,_,s in arms})==1 for f in
                            ('spec','task','kind','limits','feedback','verifier','bank')),
                    'Not an initial-file comparison')
            for i,(bank,item,s) in enumerate(arms):
                yield dict(wave=wave,trial=f'probe-v1-w{wave}-{n*2+i:02d}',stem=bank.stem,
                           pair=key[1],config=item['config'],family=item['family'],slot=s,
                           arm=s['origin'],role=item['activity'],parent=None)


def blocks(entries):
    jobs = list(schedule(entries))
    offsets = [0,*range(2,len(jobs),10)]
    for i,j in zip(offsets,offsets[1:]+[len(jobs)],strict=True):
        yield 'history-'+jobs[i]['trial'],jobs[i:j]


def control(entry):
    """Trusted gate only. Never include this witness in the model context."""
    bank,_,_,job = entry
    gate = bank.engine
    if bank.stem=='adaptive':
        return gate.encode(gate.witness(job))
    if bank.stem=='responses':
        return gate.design.encode(gate.search.solutions(job)[0])
    if bank.stem=='cancellation':
        return gate.design.probes.encode(gate.design.solutions(job)[0])
    if bank.stem=='stereo':
        return gate.design.encode(gate.design.solutions(job)[0])
    require(bank.stem=='search','Unknown probe')
    return json.dumps(job.solutions()[0])


def verifier_sources(bank):
    """Resolve file pins and the distinct list of authenticated parent deliveries."""
    from pathlib import Path
    from research.phase_ii.audit import fingerprint
    from research.phase_iv6.coverage import digest
    for key,value in bank.engine.Grade.identity().items():
        if key=='parents':
            require(bank.stem=='cancellation','Unexpected non-file dependency')
            model = bank.engine.model
            parents = list(model.originals())
            require(len(parents)==2 and [fingerprint(src) for _,src in parents]==value,
                    'Changed parent deliveries')
            yield model.DATA/'transfer.jsonl'
            continue
        path = Path(key)
        require(path.is_file() and digest(path)==value,'Incorrect verifier file')
        yield path
