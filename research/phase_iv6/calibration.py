"""Offline reader for the first sealed repeat batches and stratified VCS observations."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv import suite
from research.phase_iii.challenges import observation
from . import cross, receipts, restart
from .coverage import ROOT, digest, read, require

DATA = ROOT/'calibration'
INDEX = '3ecd467ba4787574ae071dff5e7b238a5bab2274c9c1f182322995c49cd4a221'
INDUSTRIAL = '72c2a680e94aca6fac49f54630a771289935587849d0025393689d5f9f5400cf'


def check(sample, inputs, observed):
    mat,src = inputs
    require(observation(sample['observation'])==observation(observed)
            and all(sample[k]==sha256(raw.encode()).hexdigest()
                    for k,raw in [('source',src),('bench',mat[0]),('vectors',mat[1])]),
            'Simulator input or output drift')


def cross_check(folder, prefix, simulate):
    require(digest(folder/'index.jsonl')==INDEX and digest(folder/'industrial.jsonl')==INDUSTRIAL,
            'Industrial evidence changed')
    jobs = {x['trial']:x for x in receipts.original()}
    sources = {x['config']:x for x in read(ROOT/'original.jsonl')}
    rows = []
    docs = {}
    for item in read(folder/'index.jsonl'):
        root = folder/item['batch']
        require(digest(root/'manifest.json')==item['seal'],'Batch changed')
        meta = json.loads((root/'manifest.json').read_text())
        for name in ['results','sessions']:
            require(digest(root/(name+'.jsonl'))==meta[name], 'Bad batch content')
        rows.extend(read(root/'results.jsonl'))
        docs.update({x['slot']['trial']:x for x in read(root/'sessions.jsonl')})
    samples = list(read(folder/'industrial.jsonl'))
    pairs = {(r['group'],r['title']):r for r in samples}
    selected = list(cross.select(rows[:110]))
    require(len(pairs)==len(samples)==31 and len(selected)==23,'Changed sampling frame')
    for r in selected:
        key = r['trial']
        sample = pairs.pop(('vcs-sample1',key))
        doc = docs[key]
        is_pattern = r['family']=='pin_atpg'
        require(r['source']==sha256(doc['submission'].encode()).hexdigest() and
                sample['observation']['status']==('pass' if r['reward'] or is_pattern else 'counterexample'),
                'Wrong artifact or simulator verdict')
        if simulate:
            job = jobs[key]
            with TemporaryDirectory() as tmp:
                _,_,grader,_ = suite.materialize(job['profile'],sources[job['config']]['prior'],
                                                Path(tmp)/'input',prefix)
                path = Path(tmp)/doc['task']['deliverable']
                path.write_bytes(doc['submission'].encode())
                result = grader.evaluate(path,'terminal')
                require(result['reward']==r['reward'] and result['category']==r['category'],'Changed reward')
                inputs = cross.confirm(prefix,r['family'],grader,doc['submission'],result)
                check(sample,inputs,result['observation'])
    doc = docs['iv6-1-burst-scope-038-B']
    require(doc['audit']['source']==sha256(doc['submission'].encode()).hexdigest()==restart.SUBMISSION
            and doc['audit']['reward']==0,'Missing reviewed gap')
    controls = restart.controls(prefix,doc['submission']) if simulate else {}
    for name in ['parallel','linear','submitted','local_edit']:
        for event in (0,1):
            item = pairs.pop(('vcs-restart',name+'-'+str(event)))
            status = 'counterexample' if name=='submitted' and event else 'pass'
            require(item['observation']['status']==status,'Changed restart outcome')
            if simulate:
                require(observation(controls[name][event])==item['observation'],'Restart mismatch')
    require(not pairs, 'Unexpected additional result')
    return dict(submissions=len(selected),selection_frame=sum(r['submitted'] for r in rows[:110]),
                successful_deliveries=sum(r['reward']==1 for r in selected),restart_executions=8,
                vcs_compile_seconds=sum(r['compile_seconds'] for r in samples),
                vcs_run_seconds=sum(r['run_seconds'] for r in samples),open_regraded=simulate)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    stats = receipts.inspect(DATA,DATA/'index.jsonl',INDEX)
    print(json.dumps(dict(stats,industrial=cross_check(DATA,args.prefix,args.simulate)),indent=2))


if __name__=='__main__':
    main()
