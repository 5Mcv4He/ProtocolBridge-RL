"""Independent pin observations of finite calibration submissions, never used as rewards."""
import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from . import radio, serial_review
from .coverage import read, require, freeze, digest


def probes(root,index,pin,prefix):
    require(digest(index)==pin,'Unknown schedule')
    seen = set()
    for entry in read(index):
        p = root/entry['batch']
        require(digest(p/'seal.json')==entry['seal'] and
                digest(p/'records.jsonl')==json.loads((p/'seal.json').read_text())['evidence'],'Changed observations')
        for doc in read(p/'records.jsonl'):
            slot = doc['slot']
            task = slot['task']
            if not task.startswith(('i2c_','swd_read_','rffe_register_')):
                continue
            require(slot['trial'] not in seen,'Repeated trial')
            seen.add(slot['trial'])
            if not doc['audit']['submitted']:
                continue
            src = doc['submission']
            key = sha256(src.encode()).hexdigest()
            goal = doc['terminal']
            require(key==goal['source_sha256'],'Different submission')
            record = dict(trial=slot['trial'],task=task,source=key,industrial=goal['category'],
                          reward=goal['reward'],seal=doc['seal'])
            if goal['category']=='invalid_submission':
                yield dict(record,observation=None)
                continue
            if task.startswith('rffe_'):
                results = [radio.probe(task,src,prefix)]
            else:
                results = list(serial_review.observe(task,src,prefix))
            for observation in results:
                yield dict(record,observation=observation)


def outcome(record):
    z = record['observation']
    if not z:
        return 'not run'
    if z['status'] not in ('pass','counterexample','ownership','undriven_or_unknown','payload','parity','park'):
        return z['status']
    if record['reward'] is None:
        return 'no binary verdict'
    return 'same direction' if (z['status']=='pass')==bool(record['reward']) else 'inspect difference'


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('root','index','destination'):
        p.add_argument(arg,type=Path)
    p.add_argument('--sha256',required=True)
    p.add_argument('--prefix',type=Path)
    a = p.parse_args()
    records = list(probes(a.root,a.index,a.sha256,a.prefix))
    require(records,'No applicable submissions')
    print(freeze(a.destination,records),len({r['trial'] for r in records}),Counter(map(outcome,records)))
