"""Cross-check a stratified VCS replay against the source-bound open simulations."""
from collections import Counter
from pathlib import Path
import argparse
import json
import math
import re

from . import write_gap as gap
from .receiver import ROOT
from .exchange import require

bank = gap.bank
MAPS = ('a2p_r1_carry_word_v1','a2pr_two_targets_v1')


def response_samples():
    rows = bank.records('response-edge.jsonl')
    bank.edge.check(rows)
    return [r for r in rows if (r['control'] and r['task'] in MAPS and r['mode'] in ('original','opposite'))
            or (not r['control'] and r['historical']==1 and r['status']=='compile_error')]


def pairing_samples(packages):
    rows = bank.records('write-gap.jsonl')
    gap.review(packages,rows)
    return [r for r in rows if r['trial']=='guarded-repair-4']


def compare(record,original):
    fields = ('task','source','bench','vectors')
    keys = ('mode','name') if 'mode' in original else ('trial','variant','first')
    require(all(record[k]==original[k] for k in fields+keys),'Wrong source or schedule')
    require(record['vcs']=='O-2018.09-SP2','Unexpected tool')
    for stage in ('compile','run'):
        sec = record[stage+'_seconds']
        require(record[stage+'_exit']==0 and math.isfinite(sec) and sec>0 and
                re.fullmatch('[0-9a-f]{64}',record[stage+'_sha256']),'Incomplete tool evidence')
    total = record['elapsed']
    require(math.isfinite(total) and total>=record['compile_seconds']+record['run_seconds'],
            'Inconsistent tool time')
    if original['status']=='compile_error':
        require(original['historical']==1 and not original['control'] and
                bank.observation(record)==dict(status='pass',observations=original['inputs']),
                'Review historical result separately')
        return 'vcs_only_pass'
    require(bank.observation(original)==bank.observation(record),'Different first result')
    return record['status']


def audit(kind,reference,records):
    expected = {'response':22,'pairing':18}[kind]
    require(len(reference)==len(records)==expected,'Wrong sample count')
    counts = Counter(compare(r,z) for r,z in zip(records,reference,strict=True))
    return dict(results=counts,seconds=round(sum(r['elapsed'] for r in records),3))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packages',type=Path)
    args = parser.parse_args()
    for which,src in [('response',response_samples()),('pairing',pairing_samples(args.packages))]:
        obj = json.loads((ROOT/(which+'-vcs.json')).read_text())
        print(which,json.dumps(audit(which,src,obj)))
