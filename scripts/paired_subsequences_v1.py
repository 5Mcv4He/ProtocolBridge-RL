"""Materialize two research starts from one observed FIFO trace, outside the qualified Agent pool."""
import argparse
import json
from pathlib import Path

from task_families.fifo_subset_v1 import pairs


def produce(destination):
    plan = pairs.read(pairs.PLAN)
    pairs.require(plan==pairs.design(),'Changed production rule')
    matched = {}
    for condition in plan['match']['sequence']:
        meta,spec,raw = pairs.candidate(condition)
        pairs.require(pairs.sha256(raw).hexdigest()==plan['cases'][condition]['original']['source'],
                      'Different parent')
        matched[condition] = meta,spec,raw
    pairs.require(len({v[1] for v in matched.values()})==1 and
                  len({v[2] for v in matched.values()})==2,'Unmatched starting pair')
    destination.mkdir(parents=True,exist_ok=False)
    for condition,(meta,spec,raw) in matched.items():
        folder = destination/condition
        (folder/'workspace').mkdir(parents=True)
        (folder/'spec.md').write_bytes(spec.encode())
        (folder/'workspace/tests.json').write_bytes(raw)
        # Keep the condition and source links on the researcher side.
        (folder/'origin.json').write_text(json.dumps(meta,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    produce(parser.parse_args().destination)
