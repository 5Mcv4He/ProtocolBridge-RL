"""Post-publication edge check. Preserve every prior reward and never restore a withdrawal."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from research.phase_v import registry
from research.phase_vi.assets import pin,require
from . import repeat_edges as edge,edge_cases,stutter,contracts,systems
from .holdout import REPORT
from ..archive import digest


def files(name):
    path=REPORT/(name+'.ndjson.gz')
    require(digest(path)==json.loads((REPORT/'integrity.json').read_bytes())[path.name],'Unpinned evidence')
    with gzip.open(path) as stream:
        return [json.loads(x) for x in stream]


def current(history):
    quarantine={r['source'] for r in files('risk-rejection')}
    assessed={r['trial']:r for r in history}
    require(len(assessed)==len(history),'Duplicate replay')
    for row in registry.query(latest=True):
        prior=row['current_reward']
        r=assessed.pop(row['trial'],None)
        if r:
            require(r['current']==prior and row['reward']==1,'Predecessor drift')
        revoke=bool(r and r['errors'] and prior==1)
        status='not_replayed' if not r else 'counterexample' if r['errors'] else 'no_difference'
        hold=bool(r and r['source'] in quarantine)
        yield dict(row,compiler_quarantine=hold,retain_positive=prior==1 and not (revoke or hold),
                   phase_v_reward=prior,edge_review=status,edge_source=r['source'] if r else None,
            current_reward=0 if revoke else prior,current_repair=False if revoke else row['current_repair'],
            outside_panels=False if revoke else row['outside_panels'])
    require(not assessed,'Missing session')


def summary(history):
    data=list(current(history))
    old=list(registry.query(latest=True))
    changes=[r['trial'] for r in data if r['phase_v_reward']!=r['current_reward']]
    require({r['trial'] for r,_,_,_,_ in edge_cases.failures()}==set(changes),'Unknown withdrawal')
    return dict(before=registry.counts(old),after=registry.counts(data),withdrawals=changes,
                compiler_quarantine=[r['trial'] for r in data if r['compiler_quarantine']],
                remaining_after_both=sum(r['retain_positive'] for r in data),
                total=len(history),sources=len({x['source'] for x in history}),
                signatures=dict(Counter(x['edge_review'] for x in data)))


def score(name,path):
    mod,c,_=next(r for r in edge.tasks() if r[1].name==name)
    g=contracts.verifier(mod,c)
    text=path.read_text()
    result=dict(method='repeat-edge-1',source=pin(text),task=name)
    try:
        scores=[systems.check(g,text,key) for key in ('terminal','heldout')]
        result['original']=scores
        if not all(r['reward']==1 for r in scores):
            return dict(result,reward=0 if any(r['reward']==0 for r in scores) else None,
                        category='not_qualified_by_original')
        panel=edge.repeated(mod,c)
        require(panel[-1]>0,'Vacuous panel')
        response=edge.inspect(text,panel)
    except ValueError as exc:
        if str(exc) not in ('Inconclusive simulation','Missing cycles','Compilation error'):
            raise
        return dict(result,reward=None,category='inconclusive')
    return dict(result,reward=int(not response['errors']),
                category='counterexample' if response['errors'] else 'pass',
                vectors=pin(str(panel[1])),**response)


def audit(get,simulate):
    controls=get('edge-panel.ndjson.gz')
    rows=get('edge-history.ndjson.gz')
    mini,=get('edge-repairs.ndjson.gz')
    direct,=get('stutter.ndjson.gz')
    require(len(controls)==len({r['task'] for r in controls})==140
            and all(v['changes'] and v['legal']==2 for v in controls),'Empty challenge')
    require(Counter(r['source'] for r in rows if r['task'] in {x['task'] for x in direct['records']})==
            Counter(r['sha'] for r in direct['records']),'Wrong related set')
    require({r['source'] for r in rows if r['current']==1 and r['errors']}==
            {r['old'] for r in mini['corrections']},'Wrong identities')
    if simulate:
        require(list(edge.qualify())==controls and list(edge.check())==rows,'Campaign drift')
        require(direct==stutter.audit() and mini==edge_cases.audit(),'Correction drift')
    resolved=get('contrast-vcs.ndjson.gz')+get('stutter-vcs.ndjson.gz')
    rejected=get('driver-rejection.ndjson.gz')
    expected=[m for m in mini['panel'] if m['object']!='bus_controller_direct_scoreboard_v1']
    # The bus recheck includes the additional data-pin perturbation.
    if simulate:
        expected.extend(m for m,*_ in stutter.industrial())
        for m in expected:
            found,=[r for r in resolved+rejected if r['source']==m['source']]
            require(all(found[k]==v for k,v in m.items()),'Changed industrial material')
    require(len(resolved)==18 and len(rejected)==2 and all(r['open']==r['industrial'] for r in resolved)
        and all(r['code'] and r['reason']=='incompatible_procedural_drivers' for r in rejected),
        'Incomplete receipt')
    from . import risk
    return dict(secondary=risk.review(get,simulate),contracts=len(controls),transition_min=min(x['changes'] for x in controls),
        references=sum(x['legal'] for x in controls),affected=summary(rows),
        industrial=dict(equal=len(resolved),compiler_rejection=len(rejected)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial')
    parser.add_argument('--export',type=Path)
    parser.add_argument('--score',nargs=2,metavar=('TASK','CANDIDATE'))
    args=parser.parse_args()
    if args.score:
        print(json.dumps(score(args.score[0],Path(args.score[1]))))
    else:
        history=files('edge-history')
        report=summary(history)
        if args.export:
            with args.export.open('x') as out:
                for item in current(history):
                    print(json.dumps(item,sort_keys=True),file=out)
        if args.trial:
            report,=[r for r in current(history) if r['trial']==args.trial]
        print(json.dumps(report,indent=2))
