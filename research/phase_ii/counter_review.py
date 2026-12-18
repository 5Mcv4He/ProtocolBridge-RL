"""Distinguish a non-terminating reset loop from a service outage, without changing the reward."""
import argparse
from itertools import islice
import json
from pathlib import Path

from .events import register_events,CHECKER
from .challenge import simulate,bench,fingerprint,require
from . import study

KEY='be7c461bbc02f49f3c866716f5ddc39e53b0c80f4bdc7a7aadb0c7c548e358f9'


def candidates():
    data=json.loads((study.ROOT/'block1'/'block1-01-05.json').read_text())
    item=study.replay(data)
    grade=data['public']['public-04']
    text=data['trace'][2]['action']['content']
    require(item['reward'] is None and not item['submitted'] and grade['compile_exit']==0
            and grade['simulation_exit']==137 and fingerprint(text)==grade['source_sha256']==KEY,
            'Unexpected failure')
    wide=text.replace('logic [3:0] i;', 'logic [4:0] i;')
    require(text!=wide and '& ~write_data' in wide,'Changed fault')
    return {'original':text,'wide':wide,'wide_wrong_mask':wide.replace('& ~write_data','& write_data')}


def review(prefix):
    for label,text in candidates().items():
        events=register_events(True)
        if label=='original':
            events=islice(events,36)
        schedule=bench(events,(1,1,1,4,8,8,1),CHECKER)
        result=simulate(prefix,schedule,text)
        print(json.dumps(dict(label=label,source=fingerprint(text),events=schedule[2],**result)),flush=True)
        require(result['status']=={'original':'simulation_timeout','wide':'pass',
                'wide_wrong_mask':'counterexample'}[label],'Unexpected result')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path)
    review(parser.parse_args().prefix)
