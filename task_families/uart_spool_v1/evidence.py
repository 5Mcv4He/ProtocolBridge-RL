"""Recompute control identities, compare both simulators, aggregate paired build times."""
import json
import math
from pathlib import Path
import re

from . import campaign as cp
from .generate import require

ROOT=Path('experiments/phase-ii/uart-spool')


def verify(root=ROOT):
    systems={}
    observations=[]
    for engine in ('icarus','vcs'):
        rows=[json.loads(s) for s in (root/(engine+'.jsonl')).read_text().splitlines()]
        systems[engine]=cp.verify(rows)
        signals=[]
        for (c,label,reuse),r in zip(cp.plan(),rows):
            require(r['observations']==cp.inputs(c,label)[2] and
                    r['vectors']==[x['vectors'] for x in r['runs']], 'Wrong schedule')
            for event in r['runs']+r['builds']:
                require(math.isfinite(event['seconds']) and event['seconds']>0 and
                        all(re.fullmatch('[0-9a-f]{64}',event[k]) for k in ('binary','stdout')),
                        'Missing evidence')
            signals.extend(cp.validate(c,label,r))
        observations.append(signals)
    require(observations[0]==observations[1],'Cross-simulator mismatch')
    return systems


if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
