"""Test the actual callback with historical public responses. No network access."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import read,require,digest
from . import suite
from .channels import v


def run(entry,doc,dest,prefix):
    slot = doc['slot']
    require({k:w for k,w in slot.items() if k!='trial'}==entry['slot'] and
            entry['source']=='current','Not the same condition')
    calls = iter(doc['calls'])
    def replay(n,body,timeout):
        rec = next(calls)
        require(v.api.digest(body)==rec['request'],'Request drift')
        return rec['response']
    r = suite.interact(entry,dest,replay,prefix)
    require(next(calls,None) is None and all(doc['audit'][k]==r[k]
            for k in ('submitted','category','reward')),'Callback drift')
    return dict(bank=entry['bank'],trial=slot['trial'],body_checks=len(doc['calls']),**r)


def verify(root,prefix):
    by_id = {r['key']:r for r in suite.roster()}
    check = suite.ROOT/'callback-checks.jsonl'
    require(digest(check)=='688a2357a1101d40cccb83da51b9c98f8b34df2924ec2bf3e63377fe97f88924',
            'Changed callback evidence')
    jobs = {i['trial']:i for i in read(check)}
    root.mkdir(parents=True)
    for kind in ('calibration','development'):
        for path in sorted((suite.ROOT/kind).glob('*/records.jsonl')):
            for d in read(path):
                item = jobs.pop(d['slot']['trial'],None)
                if item:
                    require(run(by_id[item['key']],d,root/item['key'],prefix)==item,
                            'Changed callback result')
    require(not jobs,'Missing source')


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('dest',type=Path)
    p.add_argument('--prefix',type=Path)
    a = p.parse_args()
    verify(a.dest,a.prefix)
