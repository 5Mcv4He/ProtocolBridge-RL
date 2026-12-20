"""Connect open RFFE observations to archived submissions and to a specific VIP recheck."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
from research.phase_iii.lineage import PRIOR, consumer
from .coverage import ROOT, read, require, digest
from .radio import campaign, stimulus, probe

PIN = 'faba00c9827582994ebb831027d5589a40e8164378955dab686ebae9a0b95106'


def inputs(combined):
    for task in sorted(campaign.TASKS):
        for case in ('reference','alternate','controls/park_not_zero','controls/wrong_update_semantics'):
            name = task+'-'+case.split('/')[-1]
            yield name,task,(Path('tasks')/task/(case+'.sv')).read_text(),None
    for task,row in consumer.load(combined,PRIOR):
        if task['task'] in campaign.TASKS and row['cohort']=='primary' and row['submitted']:
            require(row['reward']==0 and sha256(row['submission'].encode()).hexdigest()==row['source'],
                    'Changed historical submission')
            yield row['trial'],task['task'],row['submission'],row['category']


def check(items):
    require(len(items)==len({r['case'] for r in items})==16,'Missing or repeated case')
    for row in items:
        name,task,r,o = row['case'],row['task'],row['industrial'],row['open']
        tb,answers = stimulus(task)
        examples,_ = campaign.corpus(campaign.TASKS[task],'terminal')
        tx = str(len(examples))+'\n'+'\n'.join(' '.join(map(str,x)) for x in examples)+'\n'
        require(row['observer']==digest(Path(__file__).with_name('radio.py')) and
                r['task']==task and o['source']==r['source'] and len(answers)==o['reads']==64 and
                r['inputs']==sha256(tx.encode()).hexdigest() and o['bench']==sha256(tb.encode()).hexdigest()
                and r['verifier']==digest(Path(campaign.__file__).with_name('tb.sv'))
                and r['grader']==digest(campaign.__file__),'Code, artifact or traffic mismatch')
        expected = int(name in (task+'-reference',task+'-alternate'))
        require(r['reward']==row['expected']==expected==int(o['status']=='pass') and
                o['status'] in ('pass','ownership','park','payload','undriven_or_unknown','parity') and
                (r['category']=='pass')==bool(expected),'Verdict disagreement')
        if row['original']:
            require(r['category']==row['original'],'Changed industrial classification')
        elif not expected:
            require((name,o['status'],o['first_read'],r['category']) in (
                (task+'-park_not_zero','park',0,'protocol_timing_error'),
                (task+'-wrong_update_semantics','payload',16,'transaction_mismatch')),
                'Mutation detected for the wrong reason')
        if r['category']=='compile_error':
            require(r['compile_exit'] and 'simulation_exit' not in r,'Wrong compile boundary')
        else:
            require(r['compile_exit']==r['simulation_exit']==0,'Incomplete industrial execution')
        if expected:
            require(r['activity']['reads']==128 and r['activity']['frames']==224,'Missing bus activity')
    require(Counter(r['original'] for r in items)==
            {None:8,'compile_error':2,'transaction_mismatch':4,'protocol_timing_error':2},
            'Changed controls or submissions')


def replay(combined,prefix):
    require(digest(ROOT/'radio.jsonl')==PIN,'Changed release')
    records = list(read(ROOT/'radio.jsonl'))
    check(records)
    for row,(name,task,source,category) in zip(records,inputs(combined),strict=True):
        require((row['case'],row['task'],row['original'])==(name,task,category),'Source mismatch')
        result = probe(task,source,prefix)
        require(all(result[k]==row['open'][k] for k in ('source','status','first_read','bench','reads')),
                'Open observation differs')
    return Counter(r['open']['status'] for r in records)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('combined',type=Path)
    p.add_argument('--prefix',type=Path)
    args = p.parse_args()
    print(replay(args.combined,args.prefix))
