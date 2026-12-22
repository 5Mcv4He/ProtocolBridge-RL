"""Fixed-program termination study. Full policy synthesis is measured separately."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
import json
from pathlib import Path

from research.phase_iv6.coverage import freeze,require
from research.phase_ii.audit import fingerprint
from . import (consume, probe_results as probes, production_results as base, sample_metrics,
               sample_wave, stop_wave as wave, stream_delivery, stream_replay)

ROOT = probes.ROOT/'stopping'
PLAN = '5d5cf6633ef1a52b757cb802a80792cdc5cdaa5e39ca65c7f5394b23126a6288'
PIN = '5a3bbbd5947c9f7bceca5088fe64025332382902fcf8207c549a8d0bc14a8b7d'
design = wave.design


def transfer():
    """Does truncating the provided nonadaptive program solve the original optimization?"""
    for lot in design.adaptive.objects():
        job = design.Stops(lot,False)
        lengths = design.independent(job)
        require(lengths==design.oracle(job),'Inconsistent stop times')
        plan = tuple(job.program[:n] for n in lengths)
        score = design.branch_score.classify(lot,plan)
        require(not score['anticipating_pairs'] and not score['indistinct_pairs']
                and score['minimum']==lot.optima()[0],'Noncausal prefix')
        yield dict(task=lot.name,problem=job.name,program=job.program,stops=lengths,
                   optimum=score['minimum'],actual=score['work'],solves=score['work']==score['minimum'])


def shortcuts():
    """In-sample lookup ceiling and leave-one-contract-out copying, never exposed."""
    groups = defaultdict(list)
    for p in design.objects():
        if not p.assisted:
            groups[p.source('full')].append(p)
    ceiling = copy = matched = 0
    deferrals = Counter()
    for tasks in groups.values():
        targets = [design.independent(p) for p in tasks]
        ceiling += max(Counter(targets).values())
        for p,answer in zip(tasks,targets,strict=True):
            others = [t for t in tasks if t!=p]
            if others:
                matched += 1
                copy += int(design.independent(others[0])==answer)
            rows = design.logs(p)
            for n,row in zip(answer,rows,strict=True):
                t = next(i for i in range(1,len(row)+1) if
                         sum(other[:i]==row[:i] for other in rows)==1)
                require(n>=t,'Stop before unique diagnosis')
                deferrals[str(n-t)] += 1
    return dict(initial=len(groups),contracts=sum(map(len,groups.values())),
                full_lookup=ceiling,neighbor_available=matched,neighbor_solved=copy,
                delayed_instructions=dict(deferrals))


def measure(job,answer):
    """Separate stopping while unresolved from waiting too long."""
    expected = design.independent(job)
    require(expected==design.oracle(job),'Unstable label')
    early,late = [],[]
    for i,(x,y) in enumerate(zip(answer,expected,strict=True)):
        if x<y:
            early.append(i)
        if x>y:
            late.append(i)
    return dict(early=early,late=late,correct=len(expected)-len(early)-len(late),
                total=len(expected),result='early' if early else 'late' if late else 'exact')


def parents():
    seen = probes.previous()
    prior = defaultdict(list)
    entries = probes.wave.index()
    for j,d in base.documents(probes.ROOT,entries,probes.manifest(),probes.wave):
        for call in d['calls']:
            uid = call['response']['id']
            require(uid and uid not in seen,'Reused response')
            seen.add(uid)
        if j['stem']=='adaptive':
            require(d['audit']['reward']!=1,'Unexpected adaptive success')
            prior[entries[j['config']][3].base.name].append(j['trial'])
    require(len(prior)==8 and all(len(ids)==12 for ids in prior.values()),'Lost problem relation')
    return seen,prior


def audit(folder,pins,prefix):
    require(pins['plan']==PLAN and pins['prior']==probes.PIN,'Wrong stopping study')
    entries = wave.index()
    seen,prior = parents()
    before = len(seen)
    records,meters = [],[]
    for ref,jobs in base.sample_release.batches(folder,pins,list(wave.blocks(entries))):
        rows,cost = sample_wave.batch(folder/'sessions',ref,jobs,seen,entries,prefix)
        meters.append(dict(cost,batch=ref['batch']))
        for r,j in zip(rows,jobs,strict=True):
            records.append(dict(r,arm=j['arm'],pair=j['pair'],batch=ref['batch'],window=ref['batch'],
                                component='stopping',panel='stopping',phase='V',study_role='test_design',
                                current_reward=r['reward'],current_repair=r['repair'],parent_trial=None,
                                eligibility=dict(outside_panels=False,reason='shared_probe_material')))
    require(len(seen)-before==sum(x['requests'] for x in records),'Response count drift')
    for row,(j,d) in zip(records,base.documents(folder,entries,pins,wave),strict=True):
        require(j['trial']==row['trial'],'Reordered records')
        entry = entries[j['config']]
        job = entry[3]
        row['study_parents'] = prior[job.lot.base.name]
        row['cross'] = stream_replay.revisions(entry,d,prefix)
        row['termination'] = dict(result='invalid' if row['submitted'] else 'no_submission')
        if row['reward'] is not None:
            facts = measure(job,job.parse(d['submission'].encode()))
            require((facts['result']=='exact')==row['reward'],'Unconfirmed reward')
            row['termination'] = facts
    return records,meters


def pairs(rows):
    cells = defaultdict(dict)
    for r in rows:
        group = cells[r['pair'],r['wave']]
        require(r['arm'] not in group,'Duplicate position')
        group[r['arm']] = r
    for (name,rep),group in cells.items():
        a,b = group['rules'],group['reads']
        require(a['initial']==b['initial'] and a['model']==b['model'] and a['spec']!=b['spec']
                and a['study_parents']==b['study_parents'],'Nonmatched stopping problem')
        yield dict(problem=name,wave=rep,family=a['family'],rules=a['trial'],reads=b['trial'],
                   result='both' if a['reward']==b['reward']==1 else 'rules' if a['reward']==1
                   else 'reads' if b['reward']==1 else 'neither')


def build(out,pins,prefix):
    out.mkdir(parents=True,exist_ok=False)
    rows,meters = audit(ROOT,pins,prefix)
    matched = list(pairs(rows))
    require(len(matched)==24,'Unmatched trial')
    data = dict(shortcuts=shortcuts(),total=sample_metrics.counts(rows),cost=base.cost(rows,meters),
                meters=freeze(out/'meters.jsonl',meters),matched=freeze(out/'matched.jsonl',matched),
                transfer=freeze(out/'transfer.jsonl',transfer()),
                contrasts=Counter(r['result'] for r in matched))
    for field in ('arm','family'):
        data[field] = {k:dict(sample_metrics.counts(items),
                         diagnosis=Counter(r['termination']['result'] for r in items),
                         by_arm={arm:sum(r['reward']==1 for r in items if r['arm']==arm)
                                 for arm in ('rules','reads')})
                       for k,items in sample_metrics.grouped(rows,field).items()}
    return rows,data


def examples(folder,entries,pins,prefix):
    chosen = set()
    for j,d in base.documents(folder,entries,pins,wave):
        if d['audit']['reward'] is None:
            continue
        job = entries[j['config']][3]
        text = d['submission']
        lengths = job.parse(text.encode())
        kind = measure(job,lengths)['result']
        key = job.family,j['arm'],kind
        if key in chosen:
            continue
        chosen.add(key)
        require((kind=='exact')==d['audit']['reward'] and fingerprint(text)==d['audit']['source'],
                'Unverified candidate')
        mat,rtl = design.verify.hardware(job.lot.base.model,[job.program[:n] for n in lengths])
        actual = design.verify.simulate(mat,rtl,prefix)
        info = dict(task=job.name,trial=j['trial'],control=j['trial'],delivery=fingerprint(text),
                    source=fingerprint(rtl),bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                    length=mat[2],expect=base.observation(actual))
        yield info,mat,rtl


def industrial(folder,pins,prefix):
    results = list(consume.authenticated(folder/'vcs.jsonl',pins['vcs']))
    for (info,_,_),r in zip(examples(folder,wave.index(),pins,prefix),results,strict=True):
        require(info.items()<=r.items(),'Changed industrial input')
        base.verify(info,r)
    return dict(runs=len(results),trials=len({r['trial'] for r in results}),
                deliveries=len({r['delivery'] for r in results}),
                compile_seconds=sum(r['compile_seconds'] for r in results),
                run_seconds=sum(r['run_seconds'] for r in results))


def manifest():
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    require(pins['plan']==PLAN and pins['prior']==probes.PIN,'Wrong study')
    return pins


def table(name):
    if name in ('requirements','extensions'):
        return consume.authenticated(ROOT/(name+'.jsonl'),consume.single(table('integration'))[name])
    require(name in ('summary','matched','integration','industry','transfer'),'Unknown evidence')
    return consume.authenticated(ROOT/(name+'.jsonl'),manifest()[name])


if __name__=='__main__':
    from argparse import ArgumentParser
    from pathlib import Path
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('summary')
    sub.add_parser('trace').add_argument('trial')
    cli = sub.add_parser('build')
    cli.add_argument('out',type=Path)
    cli.add_argument('prefix',type=Path)
    cli.add_argument('--join',type=Path,nargs=13,
                     metavar=('ROOT','CLOCK','SAMPLES','TESTS','CODEC','HISTORY','INCREMENT',
                              'PRIOR','PROGRAMS','FLOW','FLOW_IDS','PROBES','PROBE_IDS'))
    args = parser.parse_args()
    pins = manifest()
    if args.command=='summary':
        print(json.dumps(dict(consume.single(table('summary')),industry=consume.single(table('industry')),
                              census=consume.single(table('integration'))['census']),indent=2))
    elif args.command=='trace':
        print(json.dumps(consume.single(d for j,d in base.documents(ROOT,wave.index(),pins,wave)
                                        if j['trial']==args.trial)))
    else:
        rows,stats = build(args.out,pins,args.prefix)
        require(freeze(args.out/'summary.jsonl',[stats])==pins['summary'] and
                stats['matched']==pins['matched'] and stats['transfer']==pins['transfer'],'Pair summary drift')
        require(freeze(args.out/'industry.jsonl',[industrial(ROOT,pins,args.prefix)])==
                pins['industry'],'Industrial ledger drift')
        if args.join:
            data = stream_delivery.integrate(rows,*args.join[:4],args.out,*args.join[4:9],
                                             followup=(*args.join[9:11],ROOT),probes=args.join[11:])
            require(freeze(args.out/'integration.jsonl',[data])==pins['integration'],'Ledger drift')
