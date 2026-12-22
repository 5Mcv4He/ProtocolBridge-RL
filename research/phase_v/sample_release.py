"""Audit the sample-history extension without changing earlier benchmark membership."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path

from research.phase_iv6.coverage import digest, freeze, read, require
from . import (clock_delivery, clock_release, consume, diversity, sample_data, sample_industry,
               sample_scope, sample_split, sample_wave as wave, semantics, snapshots)

ROOT = wave.DATA.parent
PANELS = ('wave', 'starts', 'split', 'scope')
PIN = 'b771248bd981fa2cccd27c8feca6b8dad4d7b34f0e2792af9232b684d716eaab'
VERSION = 'sample-history-study-v1'


def manifest():
    data = consume.single(consume.authenticated(ROOT/'study.jsonl', PIN))
    require(data['version']==VERSION and set(data['panels'])==set(PANELS), 'Wrong release')
    return data


def design(name):
    require(name in PANELS, 'Unknown study')
    if name=='scope':
        entries = sample_scope.index()
        return entries, list(sample_scope.blocks(entries))
    if name=='split':
        entries = sample_split.index()
        return entries, list(sample_split.blocks(entries))
    entries = wave.catalog()
    if name=='wave':
        for j in wave.schedule(entries):
            if j['stem'] in ('common','status') and j['wave']==1:
                def terminal(config):
                    bank,_,_,device = entries[config]
                    return bank.engine.Grade.steps.material(device,'terminal')
                require(terminal(j['config'])==terminal(j['parent']), 'Terminal material drift')
    return entries, list(wave.blocks(entries, None if name=='wave' else name))


def batches(folder, pins, blocks):
    plan = list(consume.authenticated(folder/'enrollment.jsonl', pins['plan']))
    require(plan==[j for _,jobs in blocks for j in jobs], 'Enrollment drift')
    refs = consume.authenticated(folder/'batches.jsonl', pins['batches'])
    for ref,(name,jobs) in zip(refs, blocks, strict=True):
        require(name==ref['batch'], 'Block moved')
        yield ref,jobs


def trace(trial):
    info = manifest()
    for name in PANELS:
        folder = ROOT/name
        for ref,jobs in batches(folder,info['panels'][name],design(name)[1]):
            for job in jobs:
                if job['trial']==trial:
                    path = folder/'sessions'/ref['batch']
                    require(digest(path/'seal.json')==ref['seal'], 'Seal changed')
                    pin = json.loads((path/'seal.json').read_bytes())['evidence']
                    doc = consume.single(d for d in consume.authenticated(path/'records.jsonl',pin)
                                         if d['slot']['trial']==trial)
                    require(doc['slot']==dict(job['slot'],trial=trial), 'Unbound trace')
                    return doc
    raise KeyError(trial)


def verify_revision(row, doc, cross):
    require((cross['trial'],cross['config'])==(row['trial'],row['config']), 'Wrong revision')
    edits = [(e['action_index'],e['observation']['source_sha256']) for e in doc['trace']
             if e['executed'] and e['action']['tool']=='edit']
    require(edits==[(e['action'],e['source']) for e in cross['edits']], 'Lost edit')
    end = cross['final']
    require((end is not None)==row['submitted'] and
            (not end or (end['source']==row['source'] and
                         all(row[k]==end['assigned'][k] for k in ('reward','category')))),
            'Changed verdict')


def audit(name,pins,prefix,seen,simulate=False):
    folder = ROOT/name
    entries,blocks = design(name)
    scores = list(consume.authenticated(folder/'comparisons.jsonl',pins['scores']))
    comparison = iter(scores)
    rows,meters = [],[]
    for ref,jobs in batches(folder,pins,blocks):
        sessions = folder/'sessions'
        records,cost = wave.batch(sessions,ref,jobs,seen,entries,prefix)
        meters.append(dict(cost,batch=ref['batch']))
        docs = read(sessions/ref['batch']/'records.jsonl')
        for j,r,d in zip(jobs,records,docs,strict=True):
            cross = next(comparison)
            verify_revision(r,d,cross)
            parent = entries[j['config']][1].get('parent_trial')
            rows.append(dict(r,cross=cross,batch=ref['batch'],pair=j['pair'],panel=name,
                             parent_trial=parent,study_role='sample_diagnostic',phase='V',
                             component='sample_history',current_reward=r['reward'],
                             current_repair=r['repair'],window=ref['batch'],
                             eligibility=dict(outside_panels=False,reason='sample_research_only')))
    require(len(scores)==len(rows), 'Extra grades')
    study = 'starts' if name=='starts' else None
    if simulate:
        checks = (sample_scope.examine(folder,entries,prefix) if name=='scope' else
                  sample_split.examine(folder,entries,prefix) if name=='split' else
                  wave.examine(folder,entries,prefix,study))
        require(scores==list(checks),'Grading disagreement')
    if name=='scope':
        return rows,meters,[]
    vcs = list(consume.authenticated(folder/'vcs.jsonl',pins['vcs']))
    if name=='split':
        require([(r['trial'],r['source']) for r in rows if r['reward'] is not None]==
                [(r['trial'],r['delivery']) for r in vcs], 'Split coverage drift')
        for receipt in vcs:
            sample_industry.verify(receipt,receipt)
        if simulate:
            checks = sample_industry.split_examples(folder,entries,prefix)
            for (info,_,_),receipt in zip(checks,vcs,strict=True):
                require(info.items()<=receipt.items(), 'Changed split stimulus')
                sample_industry.verify(info,receipt)
    else:
        picks = sample_industry.sample(wave.sessions(folder,entries,study))
        for (j,d,stage),receipt in zip(picks,vcs,strict=True):
            require((j['trial'],d['audit']['source'],stage)==
                    (receipt['trial'],receipt['delivery'],receipt['stage']), 'Mispaired VCS')
            sample_industry.verify(receipt,receipt)
        if simulate:
            checks = sample_industry.examples(folder,entries,prefix,study)
            for (info,_,_),receipt in zip(checks,vcs,strict=True):
                require(info.items()<=receipt.items(),'Changed VCS input')
                sample_industry.verify(info,receipt)
    return rows,meters,vcs


def bind(rows,previous):
    # One conservative group for all three designs, including the projection tasks.
    known = {r['trial'] for r in previous}
    artifacts = defaultdict(list)
    for item in previous:
        for field in ('initial','source'):
            if item.get(field):
                artifacts[item[field]].append(dict(field=field,phase=item['phase'],
                    trial=item['trial'],joint=item.get('joint')))
    parents = {r['trial']:r for r in rows if r['stem']=='screen' and r['reward']==0}
    faults = list(consume.authenticated(sample_split.design.PARENTS,sample_split.design.PIN))
    require(set(parents)=={f['trial'] for f in faults} and len(faults)==len(parents),
            'Wrong failure scope')
    for f in faults:
        r = parents[f['trial']]
        require(all(f[k]==r[k] for k in ('task','source','config')) and
                wave.fingerprint(f['submission'])==r['source'], 'Unbound parent')
    related = set()
    for r in rows:
        require(r['trial'] not in known,'Duplicate historical trial')
        links = [dict(edge,local=k,sha256=r[k]) for k in ('initial','source')
                 for edge in artifacts.get(r[k],())]
        r['prior_artifacts'] = sorted(links,key=lambda e:(e['phase'],e['trial'],e['field'],e['local']))
        related.update(e['joint'] for e in links)
        known.add(r['trial'])
        if r['parent_trial']:
            require(parents[r['parent_trial']]['source']==r['initial'],'Changed draft')
    require(None not in related and len(related)<=1, 'Recompute previous connected components')
    joint = next(iter(related),semantics.key('sample-history-shared-scaffolding-v1'))
    for r in rows:
        r['joint'] = joint


def identities(rows,encode):
    groups = defaultdict(list)
    for r in rows:
        groups[r['panel'],r['batch']].append(r)
    for (name,batch),block in groups.items():
        yield from clock_delivery.identities(block,ROOT/name/'sessions',encode)


def history_ids():
    old = snapshots.CHANNELS
    scope = old.validate()[0]['scope'].copy()
    base = old.development.parent.parent
    scope.update(manifest=old.development.name,
                 formal_index=snapshots.release.FORMAL.relative_to(base),
                 extra_index=snapshots.release.EXTRA.relative_to(base))
    seen = {x['response']['id'] for _, d in diversity.documents(base,scope) for x in d['calls']}
    for ref in clock_release.refs():
        folder = clock_release.DATA/'sessions'/ref['batch']
        seal = folder/'seal.json'
        require(digest(seal)==ref['seal'],'Changed previous study')
        for doc in consume.authenticated(folder/'records.jsonl',json.loads(seal.read_bytes())['evidence']):
            for call in doc['calls']:
                key = call['response']['id']
                require(key and key not in seen,'Duplicate request history')
                seen.add(key)
    return seen


def results(panels,prefix,out,simulate=False):
    from .sample_metrics import report
    out.mkdir(parents=True,exist_ok=False)
    seen = history_ids()
    before = len(seen)
    rows,meters,industry = [],[],[]
    for name in PANELS:
        records,cost,vcs = audit(name,panels[name],prefix,seen,simulate)
        rows.extend(records)
        meters.extend(cost)
        industry.extend(vcs)
    totals = {k:sum(m[k] for m in meters) for k in ('requests','tokens','cache','output',
              'request_s','grade_s','elapsed','undiscounted_micro_cny','peak_estimate_micro_cny')}
    require(all(totals[k]==sum(r[k] for r in rows) for k in ('requests','tokens','cache','output'))
            and len(seen)-before==totals['requests'], 'Billing denominator mismatch')
    totals['server_epoch'] = [min(m['server_epoch'][0] for m in meters),
                              max(m['server_epoch'][1] for m in meters)]
    trials = {r['trial'] for r in industry}
    require({r['trial'] for r in rows if r['public_gap']}<=trials,'Missing industrial gap')
    industrial = dict(stages=Counter(r['stage'] for r in industry), trials=len(trials),
                      files=len({r['delivery'] for r in industry}),
                      program_underlay=sum(r['trial'] in trials and r['stem'] in ('screen','split') for r in rows),
                      compile_seconds=sum(r['compile_seconds'] for r in industry),
                      simulation_seconds=sum(r['run_seconds'] for r in industry))
    stats = dict(report(rows),cost=totals,industrial=industrial,prior_response_ids=before,
                 meters=freeze(out/'meters.jsonl',meters))
    return rows,stats


def integrate(rows,root,clock,out,codec,history,increment):
    prev = consume.single(clock_release.table('summary'))
    extra = list(consume.authenticated(clock,prev['ledger']))
    previous = list(consume.rows(root,snapshots.CHANNELS.current))
    require(clock_delivery.merged(root,extra)==prev['census'],'Old census mismatch')
    bind(rows,previous+extra)
    from .sample_coverage import bridge
    coverage = freeze(out/'requirements.jsonl',bridge(root,extra,rows))
    ledger = freeze(out/'ledger.jsonl',rows)
    totals = clock_delivery.merged(root,extra+rows)
    ids = list(identities(rows,semantics.chatml(codec)))
    old = [*consume.authenticated(history,sample_data.HISTORY),
           *consume.authenticated(increment,sample_data.INCREMENT)]
    overlap = {k:len({r[k] for r in ids if k in r} & {r[k] for r in old if k in r})
               for k in (*diversity.INPUTS,*diversity.OUTPUTS,'initial','spec','delivery')}
    stats = diversity.report(old+ids)
    links = {r['trial']:r['prior_artifacts'] for r in rows if r['prior_artifacts']}
    return dict(census=totals,requirements=coverage,ledger=ledger,prior_artifacts=links,identities=freeze(out/'identities.jsonl',ids),
                overlap=overlap,added=diversity.counts(ids),joined=stats)


def table(name):
    require(name in ('results','integration'),'Wrong table')
    return consume.single(consume.authenticated(ROOT/(name+'.jsonl'),manifest()[name]))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='action',required=True)
    sub.add_parser('summary')
    sub.add_parser('trace').add_argument('trial')
    build = sub.add_parser('build')
    build.add_argument('out',type=Path)
    build.add_argument('prefix',type=Path)
    build.add_argument('--simulate',action='store_true')
    build.add_argument('--join',type=Path,nargs=5,metavar=('ROOT','CLOCK','CODEC','HISTORY','INCREMENT'))
    a = cli.parse_args()
    if a.action=='build':
        pins = manifest()
        rows,summary = results(pins['panels'],a.prefix,a.out,a.simulate)
        require(freeze(a.out/'results.jsonl',[summary])==pins['results'],'Study drift')
        if a.join:
            root,clock,codec,history,increment = a.join
            data = integrate(rows,root,clock,a.out,codec,history,increment)
            require(freeze(a.out/'integration.jsonl',[data])==pins['integration'],'Ledger drift')
    elif a.action=='trace':
        print(json.dumps(trace(a.trial),ensure_ascii=False))
    else:
        print(json.dumps(dict(table('results'),census=table('integration')['census']),indent=2))
