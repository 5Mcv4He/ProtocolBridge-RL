"""Compare three and five public tests without changing the overall action budget."""
from collections import Counter,defaultdict
from pathlib import Path
import json

from research.phase_iv6.coverage import digest,freeze,read,require
from . import (capture_results,consume,host_results as prior,production_results as study,
               queue_budget as wave,registry,sample_industry,sample_metrics,sample_wave)

ROOT = registry.ROOT/'queue-budget'
PLAN = 'f5388d007469fe538042b3cace064ed9b8bf71aef6f8773a94d1765653a89cda'
PIN = 'ee406e752be8dee78de183417544bb6ab1c494415ce0b081ee1b210e7635b40b'


def table(name):
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    require(pins['prior']==prior.PIN and pins['plan']==PLAN,'Changed budget release')
    require(name in ('index','summary','integration','scope','pairs','checks','meters','vcs'),
            'Unknown table')
    return consume.authenticated(ROOT/(name+'.jsonl'),pins[name])


def examples(folder,pins,prefix):
    entries = wave.index()
    docs = list(study.documents(folder,entries,pins,wave))
    for ceiling in (3,5):
        arm = [(j,d) for j,d in docs if j['slot']['limits']['tests']==ceiling]
        chosen = {j['trial'] for j,_,_ in sample_industry.sample(arm,None)}
        yield from sample_industry.stimuli(arm,entries,prefix,None,None)
        for j,d in arm:
            if d['audit']['reward']==1 and j['trial'] not in chosen:
                yield from sample_industry.stimuli([(j,d)],entries,prefix,None,None)


def pairs(rows):
    matches = defaultdict(dict)
    for r in rows:
        a = matches[r['condition'],r['wave']]
        budget = r['limits']['tests']
        require(budget not in a,'Duplicate match')
        a[budget] = r
    require(len(matches)==24,'Incomplete experiment')
    for cell in matches.values():
        a,b = cell[3],cell[5]
        require(a['limits']==dict(b['limits'],tests=3) and all(a[k]==b[k] for k in (
                'task','initial','spec','origin','model','runtime','feedback','verifier'))
                and a['config']!=b['config'],'Additional intervention')
        def arm(r):
            edits = r['cross']['edits']
            first = next((e['action'] for e in edits if e['assigned']['reward']==1),None)
            return dict(trial=r['trial'],used=r['tests'],reward=r['reward'],submitted=r['submitted'],
                        ever=first is not None,lost=first is not None and r['reward']!=1,
                        first_action=first,stop=r['stop'],untested=r['untested'],
                        tokens=r['tokens'],requests=r['requests'])
        yield dict(task=a['task'],origin=a['origin'],wave=a['wave'],three=arm(a),five=arm(b))


def describe(rows):
    paired = list(pairs(rows))
    stats = {}
    for key,n in [('three',3),('five',5)]:
        selected = [r for r in rows if r['limits']['tests']==n]
        stats[key] = dict(sample_metrics.counts(selected),
                          used=Counter(r['tests'] for r in selected),
                          reasons=Counter(r['stop'] for r in selected),
                          lost=sum(pair[key]['lost'] for pair in paired),
                          requests=sum(r['requests'] for r in selected),
                          grade_seconds=sum(r['grade_seconds'] for r in selected))
    stats['matched'] = Counter(('both' if p['three']['reward']==1 else 'five_only')
                               if p['five']['reward']==1 else
                               ('three_only' if p['three']['reward']==1 else 'neither')
                               for p in paired)
    return paired,stats


def observations(folder,pins,prefix):
    entries = wave.index()
    seen,meta,files = prior.history('host')
    rows,meters = [],[]
    for ref,jobs in study.sample_release.batches(folder,pins,list(wave.blocks(entries))):
        batch,meter = sample_wave.batch(folder/'sessions',ref,jobs,seen,entries,prefix)
        meters.append(dict(meter,batch=ref['batch']))
        for r,j in zip(batch,jobs,strict=True):
            require(r['tests']<=j['slot']['limits']['tests'],'Limit exceeded')
            rows.append(dict(r,arm=j['arm'],batch=ref['batch'],window=ref['batch'],phase='V',
                panel='queue_budget',component='capture-v1',study_role='queue_test_budget',
                current_reward=r['reward'],current_repair=r['repair'],parent_trial=None,rule=j['rule'],
                eligibility=dict(outside_panels=False,reason='budget_followup_research_only')))
    checks = []
    for r,(job,doc) in zip(rows,study.documents(folder,entries,pins,wave),strict=True):
        require(r['trial']==job['trial'],'Wrong slot')
        entry = entries[job['config']]
        r['cross'] = capture_results.examine(entry,doc,prefix)
        if r['category'] in ('pass','transition_mismatch'):
            check = r['cross']['final']['check']
            require(check['source']==r['source'],'Different audit subject')
            checks.append(dict(check,trial=r['trial'],reward=r['reward']))
            require(r['reward']==0 or check['observation']['status']=='pass','Review new positive')
    return rows,meters,meta,files,checks


def industrial(folder,pins,prefix,rows):
    vcs = list(consume.authenticated(folder/'vcs.jsonl',pins['vcs']))
    checked = {}
    for (info,_,_),record in zip(examples(folder,pins,prefix),vcs,strict=True):
        require(info.items()<=record.items(),'Changed simulation material')
        if record['status']=='compile_error':
            require(record['cause']=='conflicting_drivers' and record['compile_exit']==255
                    and record['compile_seconds']>0 and len(record['compile_sha256'])==64 and
                    'run_exit' not in record,'Unknown compiler failure')
        else:
            sample_industry.verify(info,record)
            if info['stage']=='terminal':
                checked[info['trial']] = info['delivery']
    require(all(checked.get(r['trial'])==r['source'] for r in rows if r['reward']==1),
            'Incomplete industrial review of positives')
    return checked,vcs


def build(pins,out,prefix,paths=None):
    require(pins['prior']==prior.PIN and pins['plan']==PLAN,'Different budget comparison')
    out.mkdir(parents=True,exist_ok=False)
    rows,meters,meta,files,checks = observations(ROOT,pins,prefix)
    checked,vcs = industrial(ROOT,pins,prefix,rows)
    pairs_,summary = describe(rows)
    cost = study.cost(rows,meters)
    summary.update(cost=cost,checked=len(checked),jobs=len(vcs),total=sample_metrics.counts(rows),
                   independent=Counter(str((r['reward'],r['observation']['status'])) for r in checks))
    result = {}
    def save(k,items):
        result[k] = freeze(out/(k+'.jsonl'),items)
    save('summary',[summary])
    save('checks',checks)
    save('pairs',pairs_)
    save('meters',meters)
    if paths:
        scope,joined = prior.integrate(rows,paths,out,folder=ROOT,name='queue',archives=(capture_results,prior))
        save('scope',scope)
        save('integration',[joined])
        save('index',prior.append_index(rows,meta,files,pins,cost,checked,vcs,ROOT,prior.PIN))
    return result


if __name__=='__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('prefix',type=Path)
    parser.add_argument('--join',type=Path,nargs=20,metavar='PATH')
    args = parser.parse_args()
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    actual = build(pins,args.out,args.prefix,args.join)
    require(actual.items()<=pins.items(),'Rebuild mismatch')
    print(json.dumps(actual))
