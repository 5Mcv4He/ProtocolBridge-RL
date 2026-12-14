"""Offline omission challenges against copies of actual archived observations."""
import argparse
import json
import re
from pathlib import Path

from .audit import audit, check_log, matches, require
from .campaign import classify, read
from .materials import input_rows


def challenge(directory, config):
    d = Path(directory)
    report = audit(d,config)
    c = report['contract']
    q = d/'evidence/controls'
    rows = read(q/'result.json')['rows']
    challenged = []

    def remove(name, predicate, pattern):
        row = next(x for x in rows if predicate(x))
        raw = (q/(row['label']+'.log')).read_text(errors='replace')
        text, count = re.subn(pattern,'',raw,count=1,flags=re.M)
        require(count==1, 'Challenge missed its anchor')
        t = row['reset_target']
        try:
            check_log(text,row['positive'])
        except ValueError:
            pass
        else:
            v = classify(text,0,c,input_rows(c,t),row['reset_phase'],row['pipeline'],t,row['index'])
            require(v['reward'] is None, 'Missing evidence silently accepted: '+name)
        challenged.append(name)

    pipeline = lambda x:x['pipeline']
    for name,pattern in [('target_monitor',r'^PB_ROUTE_TARGET target=1 .+$'),
                         ('overlap_switch',r'^PB_ROUTE_SWITCH .+$'),
                         ('selection',r'^PB_CONTROL .+$'),
                         ('aggregate',r'^PB_A2P_DONE .+$'),
                         ('response',r'^PB_A2P_RESPONSE_IDENTITY .+$')]:
        remove(name,pipeline,pattern)
    remove('commit',lambda x:x['reset_phase']==3 and x['positive'],r'^PB_A2P_COMMIT_RESET .+$')
    remove('truncated_negative',lambda x:not x['positive'],r'^UVM_FATAL\s*:\s*0$')
    wrong=next(x for x in rows if x['name']=='wrong_target')
    require(not matches(10,wrong['verdict']), 'Selection failure accepted as read data witness')
    challenged.append('wrong_negative_reason')
    return dict(archive_sha256=report['archive_sha256'],rejected=challenged)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory')
    parser.add_argument('config')
    args = parser.parse_args()
    print(json.dumps(challenge(args.directory,args.config),indent=2))
