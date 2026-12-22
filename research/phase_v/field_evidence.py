"""Join industrial public and terminal work to the actual graded file. No reserved outcomes."""
from collections import Counter
from argparse import ArgumentParser
import json
from pathlib import Path
from research.phase_iv6.coverage import require,freeze,digest
from . import consume,suite


PANEL = '152d8d00b22cf827c2af29ab55fb9e1a019794d44e7582c799570cc8cf5e0b8e'
RECEIPTS = '836a05fb7b2610fa9eb7a2136b20c99b41e84c5fa8429386325207d4f8915915'


def receipts(base):
    index = base/'supplement'
    jobs = list(consume.authenticated(index/'engineering.jsonl',RECEIPTS))
    by_key = {(r['trial'],r['phase']):r for r in jobs}
    require(len(by_key)==len(jobs),'Duplicate engineering record')
    for panel in consume.authenticated(index/'extra-38.jsonl',PANEL):
        if panel['batch'].startswith(('confirm-open','continuity-')):
            continue
        folder = index/panel['batch']
        require(digest(folder/"seal.json")==panel["seal"],"Seal mismatch")
        seal = json.loads((folder/"seal.json").read_bytes())
        for doc in consume.authenticated(folder/'records.jsonl',seal['evidence']):
            t = doc['slot']['trial']
            stages = dict(doc['public'])
            if doc['audit']['submitted']:
                stages['terminal'] = doc['terminal']
            for phase,raw in stages.items():
                x = by_key.pop((t,phase))
                require(x['receipt']==doc['seal'] and x['source']==raw['source_sha256']
                        and x['role']==raw['evaluation_role'] and x['task']==doc['slot']['task']
                        and all(x[k]==raw[k] for k in ('reward','category'))
                        and doc['times'][phase]==dict(role=x['role'],seconds=x['seconds'])
                        and x['seconds']>0,'Unbound field evidence')
                require(bool(x['logs'])==(x['category']!='invalid_submission') and
                        all(len(item['sha'])==64 for item in x['logs']),'Missing engineering logs')
                if phase=='terminal':
                    require(doc['audit']['source']==x['source'],'Wrong terminal source')
                yield x
    require(not by_key,'Orphan tool log')


def report(rows):
    def measures(group):
        observed = [r for r in group if r['logs']]
        def contains(x,prefix):
            return any(z['stage'].startswith(prefix) for z in x['logs'])
        return dict(evaluations=len(group),with_logs=len(observed),
                    files=len({r['source'] for r in observed}),tasks=len({r['task'] for r in observed}),
                    trials=len({r['trial'] for r in observed}),duration=sum(r['seconds'] for r in observed),
                    compile_only=sum(not contains(r,('sim','pt','synthesis')) for r in observed),
                    simulation=sum(contains(r,'sim') for r in observed),
                    stages=Counter(z['stage'] for r in observed for z in r['logs']),
                    trial_ids=sorted({r['trial'] for r in observed}))
    return {role:measures([x for x in rows if x['role']==role]) for role in ('public','terminal')}


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    args = cli.parse_args()
    print(freeze(args.out,[report(list(receipts(suite.ROOT)))]))
