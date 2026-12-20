"""Cumulative core receipts. Snapshots overlap. Never concatenate their rows."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from research.phase_iv import suite
from . import calibration, cross, receipts, renewal, stability
from .coverage import ROOT, read, digest, require

DATA = calibration.DATA
PIN = 'd5871f9e633c5a1f2033e58fb15787299bb5b1795555af075510988ecf8aaa11'
SAMPLE = 'b2b90c9781634661a4f4fbac5a039f28081a230d54894a62d183133051c0de32'


def industrial(rows,index,prefix=None,simulate=False):
    path = DATA/'second.jsonl'
    require(digest(path)==SAMPLE,'Changed VCS observations')
    prev = {r['source'] for r in cross.select(rows[:110])}
    candidates = [r for r in rows[110:590] if r['source'] not in prev]
    selected = list(cross.select(candidates,4))
    require(len(selected)==48,'Changed sampling')
    ids = {r['trial'] for r in selected}
    docs = {d['slot']['trial']:d for b in read(index)
            for d in read(DATA/b['batch']/'sessions.jsonl') if d['slot']['trial'] in ids}
    source = {x['config']:x for x in read(ROOT/'original.jsonl')}
    costs = Counter()
    for row,sample in zip(selected,read(path),strict=True):
        trial = sample['title']
        doc = docs[trial]
        require(trial==row['trial'] and sha256(doc['submission'].encode()).hexdigest()==row['source']
                and sample['observation']['status']==('pass' if row['reward'] or row['family']=='pin_atpg'
                                                     else 'counterexample'),'Changed sample')
        for key in ('compile_seconds','run_seconds'):
            require(sample[key]>0,'Missing time')
            costs[key] += sample[key]
        if simulate:
            item = source[row['config']]
            with TemporaryDirectory() as tmp:
                _,_,g,_ = suite.materialize(item['profile'],item['prior'],Path(tmp)/'start',prefix)
                src = Path(tmp)/doc['task']['deliverable']
                src.write_bytes(doc['submission'].encode())
                result = g.evaluate(src,'terminal')
                require(all(result[k]==row[k] for k in ('reward','category')),'Changed terminal result')
                inputs = cross.confirm(prefix,row['family'],g,doc['submission'],result)
                calibration.check(sample,inputs,result['observation'])
    return dict(sample=len(selected),frame=sum(x['submitted'] for x in rows[110:590]),
                by_family=Counter(x['family'] for x in selected),
                correct=sum(x['reward'] for x in selected),simulated=simulate,**costs)


def run(history,simulate=False,prefix=None):
    index = DATA/'through-0878.jsonl'
    require(digest(history)==json.loads((ROOT/'intake.json').read_text())['history'],
            'Wrong history')
    totals = receipts.inspect(DATA,index,PIN)
    rows = [r for b in read(index) for r in read(DATA/b['batch']/'results.jsonl')]
    require(len(rows)==878 and stability.rates(rows)==totals['counts'],'Wrong denominator')
    original = list(read(ROOT/'original.jsonl'))
    prior = list(read(history))
    result = stability.progress(original,prior,rows)
    result.pop('cells')
    jobs = list(renewal.allocation(original,prior,rows))
    require(result['remaining']==len(jobs),'Unreconciled work')
    return dict(totals,repeat=result,estimated_tokens=sum(j['estimate'] for j in jobs),
                industrial=industrial(rows,index,prefix,simulate))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('history',type=Path)
    p.add_argument('--prefix',type=Path)
    p.add_argument('--simulate',action='store_true')
    args = p.parse_args()
    print(json.dumps(run(args.history,args.simulate,args.prefix),indent=2))
