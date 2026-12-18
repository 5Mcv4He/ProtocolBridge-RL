"""Restricted research consumption of the five source-bound router repair starts."""
import argparse
from functools import lru_cache
import json
from pathlib import Path

from research.cross_model_v1 import bindings
from . import routing_outcomes as review
from .exchange import require,v,fingerprint
from .routing_outcomes import study,gate,ROOT


@lru_cache(maxsize=1)
def released():
    """Use only the amended role-specific bindings, never the old task label alone."""
    slots = list(study.allocation())
    runs = list(review.audit())
    require(len(slots)==len(runs)==5,'Incomplete study')
    for s,r in zip(slots,runs,strict=True):
        require(s.items()<=r.items() and r['submitted'] and r['reward'] in (0,1),
                'Incomplete consumption evidence')
    return {s['task']:s for s in slots}


def materialize(slot,root):
    require(slot==released()[slot['task']],'Unrecognized profile')
    doc = v.read(ROOT/'router-repair'/(slot['trial']+'.json'))
    require(doc['slot']==slot and doc['task']==dict(task_id=slot['task'],profile='package',
            deliverable='bridge.sv',public_tests=2),'Different tool contract')
    files = {}
    root.mkdir()
    for filename,key in [('spec.md','spec'),('bridge.sv','initial')]:
        source = doc['initial'][filename]
        require(fingerprint(source)==slot[key],'Unbound material')
        f = root/filename
        f.write_bytes(source.encode())
        files[filename] = f
    return doc['task'],files


def bind(task,root,configs,execute):
    """Trusted host. Recheck parent admission, private inputs and the stricter gate.

    execute(dest, text, material) is the operator's industrial transport. Its
    outputs must satisfy routing_gate.confirm. Neither it nor configs is public.
    """
    slot = released()[task]
    checked = bindings.qualify(configs)
    index = Path('experiments/cross-model-v1/registry/entries.jsonl')
    [row] = [r for r in map(json.loads,index.read_text().splitlines())
             if r['task_id']==task and r['kind']=='generated']
    meta,_,backend,check = bindings.select(row,configs,checked)
    grader = gate.Guard(backend,check,execute)
    require(v.api.digest(grader.binding)==slot['verifier'] and fingerprint(grader.spec)==slot['spec'],
            'Not the amended scorer')
    public,files = materialize(slot,root)
    require(public==meta,'Wrong backend')
    return dict(slot),meta,files,grader,gate.Guard.replay


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare',metavar=('TASK','NEW_DIRECTORY'),nargs=2)
    args = parser.parse_args()
    if args.prepare:
        task,dest = args.prepare
        materialize(released()[task],Path(dest))
    else:
        for s in released().values():
            print(json.dumps(s,sort_keys=True))
