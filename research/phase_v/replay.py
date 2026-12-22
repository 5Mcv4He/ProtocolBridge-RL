"""Replay authenticated historical Quick responses and rescore every submission locally."""
from argparse import ArgumentParser
import json
from pathlib import Path
from research.phase_iv6.coverage import digest,freeze,require
from . import reference,suite,comparison,consume


def check(out,prefix,*,boundaries=False):
    if boundaries:
        from . import boundary_checks
        items = [i for i in suite.roster() if i['quick'] or i['slot']['task'] in boundary_checks.targets()]
    else:
        items = suite.roster(True)
    slots = {s['trial']:i for i,s in suite.schedule(items)}
    folder = suite.ROOT/'formal'
    selected = [r for r in reference.load()[1] if r['trial'] in slots]
    expected = {r['trial']:r for r in selected}
    out.mkdir(parents=True)
    for b in consume.authenticated(folder/'formal.jsonl',reference.INDEX):
        f = folder/b['batch']
        require(digest(f/'seal.json')==b['seal'],'Wrong batch')
        pin = json.loads((f/'seal.json').read_bytes())['evidence']
        for doc in consume.authenticated(f/'records.jsonl',pin):
            trial = doc['slot']['trial']
            if trial not in slots:
                continue
            requests = []
            def send(i,body,timeout):
                call = doc['calls'][i-1]
                require(i==len(requests)+1 and suite.v.api.digest(body)==call['request'],'Request changed')
                requests.append(i)
                return call['response']
            result = reference.interact(slots[trial],out/'sessions'/trial,send,prefix,boundaries=boundaries)
            row = expected.pop(trial)
            require(len(requests)==len(doc['calls']) and
                    all(result[k]==row[k] for k in ('submitted','reward','category')) and
                    (not result['submitted'] or result['source']==row['source']),'Changed interaction')
    require(not expected,'Incomplete replay')
    evidence = list(comparison.read_panel(out/'sessions',items,'offline-replay',prefix,out/'checks',boundaries=boundaries))
    delta = comparison.compare(selected,evidence,items)
    require(delta['delta_per_start']==0,'Quick score mismatch')
    if boundaries:
        delta.update(assessment=boundary_checks.VERSION,subset='quick_and_boundary_configs')
    return freeze(out/'comparison.jsonl',[delta])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    cli.add_argument('--boundaries',action='store_true',help='Replay Quick plus every affected Standard item')
    a = cli.parse_args()
    print(check(a.out,a.prefix,boundaries=a.boundaries))
