"""Reconcile challenge coverage by trial and exercise the public catalog on the six revocations."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import require,freeze
from . import catalog,consume,overlap,pin_report,snapshots
from .input_edges import TRACES


def diagnosis():
    def enrolled(name,pin):
        return [x for x in consume.authenticated(pin_report.V.directory/(name+'.jsonl'),pin)
                if 'trial' in x]
    traces = enrolled('traces',TRACES)
    edges = enrolled('edges',overlap.EDGES)
    devices = enrolled('designs',overlap.DESIGNS)
    marked = enrolled('overlap','6c5d268834d0bbc36fb157ebe864eaeb637865a33089aa19e5007c022b7ac453')
    old = {x['trial']:x for x in traces if 'errors' in x}
    require(len(traces)==len({x['trial'] for x in traces})==1417,'Trial drift')
    hits = {t for t,x in old.items() if x['errors']}
    negatives = {t for t,x in old.items() if x['current']==0}
    require(hits<=negatives and set(old)-hits=={x['trial'] for x in edges},'Wrong input sweep')
    for r in edges:
        require(r['source']==old[r['trial']]['source'],'Replaced artifact')
    additional = {x['trial'] for x in edges if x['status']=='counterexample'}
    residual = negatives-hits-additional
    last = {x['trial'] for x in marked if x['status']=='counterexample'}
    require(last<=negatives and residual<=last,'Unexplained challenge')
    exposed = {x['trial'] for x in devices+edges if x['current']==1 and x['status']=='counterexample'}
    fresh = set(pin_report.V.validate()[0]['changes'])
    require(exposed<=fresh,'Unreviewed candidate')
    return dict(trials=len(traces),conclusive=len(old),unique_sources=len({x['source'] for x in old.values()}),
                samples=sum(x['samples'] for x in old.values()),negatives=len(negatives),sweep=len(hits),
                activation=len(additional & negatives),remaining=len(residual),directed=len(residual & last),
                not_repeated=sorted(x['trial'] for x in marked if
                                    x['previous']=='counterexample' and x['status']=='pass'),
                reproduced=len((hits|additional|last)&negatives),
                tested_successes=len(old)-len(negatives)+len(devices),
                overturned=sorted(exposed),further=sorted(fresh-exposed))


def receipts(root,prefix):
    panel = snapshots.BOUNDARIES.validate()[0]
    roster = {x['config']:x for x in catalog.inventory()}
    old = {r['trial']:r for r in consume.rows(root/'clocked',snapshots.CLOCKED.current)}
    changes = {}
    for row in consume.rows(root/'revised',snapshots.BOUNDARIES.current):
        t = row['trial']
        source = old.pop(t)
        require(all(row[k]==v for k,v in source.items() if k not in
                ('current_reward','current_category','current_repair','eligibility')),'Changed history')
        if source.get('current_reward')==row.get('current_reward'):
            require(source['eligibility']==row['eligibility'],'Eligibility drift')
        else:
            require(source['current_reward']==row['reward']==1 and row['current_reward']==0
                    and not row['eligibility']['positive_for_review'],'Wrong exclusion')
            changes[t] = row
    require(not old and set(changes)==set(panel['changes']),'Incomplete reconciliation')
    with TemporaryDirectory() as work:
        src = Path(work)/'target.sv'
        for meta,bank,d,_,text in pin_report.tasks():
            t = meta['trial']
            row = roster[changes[t]['config']]
            for name,code in [('original',text),('edited',pin_report.gate.fix(d.name,text,t))]:
                src.write_bytes(code.encode())
                result = catalog.operate(row,Path(work)/(t+'-'+name),src,prefix)
                require(result['reward']==int(name=='edited') and result['prior_reward']==1,'Catalog drift')
                yield dict(trial=t,version=name,**result)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',required=True,type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    print(freeze(args.out/'coverage.jsonl',[diagnosis()]))
    print(freeze(args.out/'catalog-check.jsonl',receipts(args.root,args.prefix)))
