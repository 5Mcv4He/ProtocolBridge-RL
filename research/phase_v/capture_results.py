"""Cross-score both rules and replay every physical delivery on independent event histories."""
from collections import Counter,defaultdict
from pathlib import Path
import json

from research.phase_iv6.coverage import freeze,require,digest,read
from . import (capture_panel as wave,capture_audit,capture_links,collector_probe,consume,
               production_results as study,registry,sample_industry,
               sample_metrics,sample_wave,
               stream_replay)

ROOT = registry.ROOT/'capture'
PLAN = '2dc59da0dab0e0d0b11746c9fe949c3c105ddeef0c414a17299c8808b77c41e5'
PIN = '007056f7e393eb0c89ee8ebb4e7361573152870c09aa2b607cac90961db30585'
design = wave.capture_wave.capture.design
RULES = {**design.RULES,**wave.collector_wave.collector.design.RULES}


def examples(folder,entries,pins,prefix):
    docs = study.documents(folder,entries,pins,wave)
    yield from sample_industry.stimuli(docs,entries,prefix,None,None)


def extra(folder,entries,pins,prefix):
    # Additional positive checks prompted by a compiler disagreement on a failure.
    docs = list(study.documents(folder,entries,pins,wave))
    chosen = {j['trial'] for j,d,stage in sample_industry.sample(docs,None)}
    more = ((j,d) for j,d in docs if d['audit']['reward']==1 and j['trial'] not in chosen)
    for record in more:
        yield from sample_industry.stimuli([record],entries,prefix,None,None)


def selections(folder,entries,pins,prefix):
    # Keep the original audit sample separate from post-discovery expansion.
    docs = list(study.documents(folder,entries,pins,wave))
    for stem in ('capture','collector'):
        group = [(j,d) for j,d in docs if j['stem']==stem]
        chosen = {j['trial'] for j,d,_ in sample_industry.sample(group,None)}
        more = [(j,d) for j,d in group if d['audit']['reward']==1 and j['trial'] not in chosen]
        for info,_,_ in sample_industry.stimuli(group,entries,prefix,None,None):
            yield info,'planned'
        for record in more:
            for info,_,_ in sample_industry.stimuli([record],entries,prefix,None,None):
                yield info,'expanded'


def industrial(folder,pins,prefix):
    results = list(consume.authenticated(folder/'vcs.jsonl',pins['vcs']))
    selected = Counter()
    rejected = set()
    for (info,label),r in zip(selections(folder,wave.index(),pins,prefix),results,strict=True):
        require(info.items()<=r.items(),'Changed industrial material')
        selected[label] += 1
        if r['status']=='compile_error':
            require(r['cause']=='conflicting_drivers' and r['compile_exit']==255 and
                    r['compile_seconds']>0 and len(r['compile_sha256'])==64 and 'run_exit' not in r,
                    'Unclassified compiler discrepancy')
            rejected.add(r['trial'])
        else:
            sample_industry.verify(info,r)
    return dict(jobs=len(results),runs=sum('run_exit' in r for r in results),
                trials=len({r['trial'] for r in results}),rejected=sorted(rejected),
                selection=selected,deliveries=len({r['delivery'] for r in results}),
                compile_seconds=sum(r['compile_seconds'] for r in results),
                run_seconds=sum(r.get('run_seconds',0) for r in results))


def examine(entry,doc,prefix):
    device = entry[3]
    facts = stream_replay.revisions(entry,doc,prefix)
    end = facts['final']
    if not end or end['assigned']['category'] not in ('pass','transition_mismatch'):
        return facts
    src = doc['submission']
    engine = entry[0].engine
    other = engine.Grade(engine.design.peer(device),prefix)
    end['alternate'] = sample_wave.grade(other,type(other).replay,src,'target.sv')
    end['check'] = capture_audit.check(device,src,prefix)
    if device.family=='swd':
        end['probe'] = collector_probe.diagnose(device,src,prefix)
        end['non_reset'] = collector_probe.diagnose(device,src,prefix,exclude_reset=True)
    if doc['slot']['trial']=='capture-v1-w2-09':
        end['aligned'] = capture_audit.check(device,src,prefix,False)
        require(end['aligned']['observation']['status']=='pass' and
                end['check']['observation']['index']==41,'Missing phase challenge')
    require(end['check']['source']==end['source'],'Different replay subject')
    return facts


def audit(folder,pins,prefix):
    require(pins['plan']==PLAN and pins['prior']==registry.PIN,'Changed study')
    entries = wave.index()
    seen = set()
    for group in registry.batches()[1]:
        for doc in consume.authenticated(registry.ROOT/group['file'],group['sha256']):
            for call in doc['calls']:
                uid = call['response']['id']
                require(uid and uid not in seen,'Repeated earlier response')
                seen.add(uid)
    before = len(seen)
    rows,meters = [],[]
    for ref,jobs in study.sample_release.batches(folder,pins,list(wave.blocks(entries))):
        block,meter = sample_wave.batch(folder/'sessions',ref,jobs,seen,entries,prefix)
        meters.append(dict(meter,batch=ref['batch']))
        require(meter.get('missing_responses',0)==sum(r.get('missing_responses',0) for r in block),
                'Unreconciled missing response')
        for r,j in zip(block,jobs,strict=True):
            rows.append(dict(r,arm=j['arm'],rule=j['rule'],batch=ref['batch'],window=ref['batch'],
                             component=j['stem']+'-v1',phase='V',panel=j['stem'],
                             study_role=j['stem']+'_research',
                             current_reward=r['reward'],current_repair=r['repair'],parent_trial=None,
                             eligibility=dict(outside_panels=False,reason='paired_rule_research_only')))
    require(len(seen)-before==sum(r['requests'] for r in rows),'Unlinked replies')
    for r,(j,d) in zip(rows,study.documents(folder,entries,pins,wave),strict=True):
        require(j['trial']==r['trial'],'Enrollment drift')
        x = examine(entries[j['config']],d,prefix)
        end = x['final']
        if end and 'check' in end and r['reward']==1:
            require(end['alternate']['reward']==0,'Accepted contradictory rules')
            if end['check']['observation']['status']!='pass':
                r.update(current_reward=0,current_repair=False,withdrawn=True)
        r['cross'] = dict(x,config=r['config'])
    return rows,meters


def paired(rows):
    cells = defaultdict(dict)
    for r in rows:
        cell = cells[r['family'],r['task'].split('_')[2],r['origin'],r['wave']]
        require(r['rule'] not in cell,'Repeated match')
        cell[r['rule']] = r
    require(len(cells)==54,'Lost pairs')
    for (family,role,start,rep),cell in sorted(cells.items()):
        a,b = [cell[k] for k in RULES[family]]
        require(a['initial']==b['initial'] and a['spec']!=b['spec'] and
                a['limits']==b['limits'] and a['verifier']==b['verifier'],'Unpaired comparison')
        yield dict(family=family,role=role,start=start,wave=rep,trials=[a['trial'],b['trial']],
                   correct=sum(x['current_reward']==1 for x in (a,b)),
                   submitted=sum(x['submitted'] for x in (a,b)),
                   equal_file=a['submitted'] and a['source']==b['source'])


def build(out,pins,prefix):
    out.mkdir(parents=True,exist_ok=False)
    controls = freeze(out/'checks.jsonl',capture_audit.controls(prefix))
    rows,meters = audit(ROOT,pins,prefix)
    evidence = []
    industry = industrial(ROOT,pins,prefix)
    checked = {r['trial'] for r in read(ROOT/'vcs.jsonl') if r['stage']=='terminal'}
    require(all(r['trial'] in checked for r in rows if r['reward']==1),'Missed positive')
    for r in rows:
        if r['trial'] in industry['rejected'] and r['reward']==1:
            r.update(current_reward=0,current_repair=False,withdrawn=True)
    for r in rows:
        end = r['cross']['final']
        if end and 'check' in end:
            evidence.append(dict(trial=r['trial'],assigned=r['reward'],alternate=end['alternate']['reward'],
                                 aligned=end.get('aligned'),probe=end.get('probe'),
                                 non_reset=end.get('non_reset'),**end['check']))
    pairs = list(paired(rows))
    total = study.cost(rows,meters)
    lost = sum(m.get('missing_responses',0) for m in meters)
    stats = dict(industry=industry,total=sample_metrics.counts(rows),cost=total,missing_replies=lost,
                 dispatched=total['requests']+lost,checks=controls,
                 withdrawals=[r['trial'] for r in rows if r.get('withdrawn')],
                 replay=freeze(out/'replay.jsonl',evidence),
                 agreements=Counter(str((e['assigned'],e['observation']['status'])) for e in evidence),
                 paired=freeze(out/'paired.jsonl',pairs),meters=freeze(out/'meters.jsonl',meters),
                 pair_success={s:Counter(p['correct'] for p in pairs if p['start']==s) for s in design.STARTS})
    for field in ('family','origin','activity','rule'):
        stats[field] = {k:sample_metrics.counts([r for r in rows if r[field]==k])
                        for k in sorted({r[field] for r in rows})}
    return rows,stats


def index(rows,folder,out,stats,pins):
    """Keep the prior trial index byte-identical. Only new rows and totals go here."""
    meta,groups = registry.batches()
    previous = set()
    for group in groups:
        docs = consume.authenticated(registry.ROOT/group['file'],group['sha256'])
        for data,doc in zip(group['rows'],docs,strict=True):
            item = dict(zip(registry.FIELDS,data,strict=True))
            registry.check(item,doc)
            if item['industrial_check']:
                previous.add(doc['audit']['source'])
    costs = meta['resources']
    for key in tuple(costs):
        costs[key] += stats['cost'][key]
    costs.update(unmetered_dispatches=stats['missing_replies'],
                 dispatches=costs['requests']+stats['missing_replies'])
    industry = meta['industry']
    results = list(consume.authenticated(folder/'vcs.jsonl',pins['vcs']))
    simulated = {r['trial']:r['delivery'] for r in results
                 if r['stage']=='terminal' and r.get('run_exit')==0}
    industry['submissions'] += sum(r['submitted'] for r in rows)
    industry['checked'] += len(simulated)
    industry['distinct'] = len(previous | set(simulated.values()))
    for tool,stage in (('VCS','compile'),('simv','run')):
        job = industry['tools'][tool]
        for r in results:
            if stage+'_seconds' in r:
                job['jobs'] += 1
                job['seconds'] += r[stage+'_seconds']
                job['nonzero_exit'] += int(r[stage+'_exit']!=0)
    # Model checks and qualification controls have different denominators.
    gates = [r for module in (wave.capture_wave,wave.collector_wave)
             for r in consume.authenticated(module.BANK.receipts()[1],module.BANK.industrial)]
    industry['capture_controls_separate'] = dict(jobs=len(gates),
        compile_seconds=sum(r['compile_seconds'] for r in gates),
        run_seconds=sum(r['run_seconds'] for r in gates))
    industry['capture_compile_rejections'] = stats['industry']['rejected']
    batches = [dict(meta,prior=registry.PIN)]
    for ref in consume.authenticated(folder/'batches.jsonl',pins['batches']):
        path = folder/'sessions'/ref['batch']/'records.jsonl'
        block = []
        for r,doc in zip((r for r in rows if r['batch']==ref['batch']),read(path),strict=True):
            registry.check(r,doc)
            if r['trial'] in simulated:
                require(r['source']==simulated[r['trial']],'Wrong industrial delivery')
            item = dict(r,industrial_check=r['trial'] in simulated,outside_panels=False)
            block.append([item[k] for k in registry.FIELDS])
        batches.append(dict(file=path.relative_to(registry.ROOT).as_posix(),sha256=digest(path),rows=block))
    return freeze(out/'index.jsonl',batches)


def manifest():
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    require(pins['prior']==registry.PIN and pins['plan']==PLAN,'Unexpected release')
    return pins


def table(name):
    if name in ('requirements','constraints','extensions','scope'):
        pin = consume.single(table('integration'))[name]
    elif name in ('checks','replay','meters','paired'):
        pin = consume.single(table('summary'))[name]
    else:
        require(name in ('index','integration','summary','vcs'),'Unknown evidence')
        pin = manifest()[name]
    return consume.authenticated(ROOT/(name+'.jsonl'),pin)


def rebuild(out,prefix,pins,paths=None):
    rows,stats = build(out,pins,prefix)
    result = dict(summary=freeze(out/'summary.jsonl',[stats]))
    if paths:
        root,events,codec,*rest = paths
        require(len(rest)==13,'Expected six ledgers and seven identity files')
        summary = capture_links.integrate(rows,ROOT,out,root,events,codec,rest[:6],rest[6:])
        result['integration'] = freeze(out/'integration.jsonl',[summary])
        # The index binds the joint groups derived from the authenticated history.
        result['index'] = index(rows,ROOT,out,stats,pins)
    return result


if __name__=='__main__':
    from argparse import ArgumentParser
    cli = ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='action',required=True)
    commands.add_parser('summary')
    verify = commands.add_parser('verify')
    verify.add_argument('out',type=Path)
    verify.add_argument('prefix',type=Path)
    verify.add_argument('--join',type=Path,nargs=16,metavar='PATH')
    args = cli.parse_args()
    pins = manifest()
    if args.action=='summary':
        print(json.dumps(consume.single(table('summary')),indent=2))
    else:
        actual = rebuild(args.out,args.prefix,pins,args.join)
        require(actual.items()<=pins.items(),'Rebuild mismatch')
        print(json.dumps(actual))
