"""Reconstruct the bounded SWD assertion panel and its link to the host response cohort."""
from collections import Counter,defaultdict
from pathlib import Path
import json

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest,freeze,read,require
from . import (capture_links,capture_results as previous,clock_delivery,consume,diversity,
               host_industry,host_wave as wave,production_results as study,registry,
               sample_metrics,sample_wave,semantics)

ROOT = registry.ROOT/'host'
PLAN = '54ea771d2b876f000b3456c90253f394b749dcfb3f26b65affd2b8eb92228bf4'
PIN = '3ceebf1ea4fa9f6f323b101fe6c049a93e0d5e2395bb7e4813ff1480949dc0e7'


def table(name):
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    require(pins['prior']==previous.PIN and pins['plan']==PLAN,'Unexpected host study')
    require(name in ('summary','index','integration','scope','vcs','effects','pairs','meters'),
            'Unknown evidence')
    return consume.authenticated(ROOT/(name+'.jsonl'),pins[name])


def delta(p,text):
    raw = text.encode()
    try:
        rule = wave.engine.parse(p,raw)
    except ValueError:
        return dict(source=fingerprint(text),assigned=dict(reward=None),error='invalid')
    diff = wave.engine.compare(p,rule,'terminal')
    valid = not any(diff[k] for k in ('hit','same','following'))
    return dict(source=fingerprint(text),assigned=dict(reward=int(valid)),differences=diff,
                signature=fingerprint(wave.host.signature(p,rule).hex()))


def replay(p,doc):
    path = []
    for e in doc['trace']:
        if e['executed'] and e['action']['tool']=='edit':
            a = delta(p,e['action']['content'])
            require(a['source']==e['observation']['source_sha256'],'Unbound edit')
            path.append(a)
    end = None
    if 'submission' in doc:
        end = delta(p,doc['submission'])
        require(end['source']==doc['audit']['source'] and
                end['assigned']['reward']==doc['audit']['reward'],'Incorrect terminal replay')
        other = consume.single(x for x in wave.host.objects() if x.pins==p.pins and x.name!=p.name)
        end['alternate'] = delta(other,doc['submission'])['assigned']
        require(not (end['assigned']['reward'] and end['alternate']['reward']),'Contradictory answers')
    return dict(edits=path,final=end)


def paired(rows):
    for axis in ('syntax','spec'):
        groups = defaultdict(list)
        for r in rows:
            groups[(r['spec'] if axis=='syntax' else r['initial']),r['wave']].append(r)
        require(len(groups)==18,'Unpaired cohort')
        for a,b in groups.values():
            x,y = (z['cross']['final'] or {} for z in (a,b))
            require((a['initial']==b['initial'])==(axis=='spec') and
                    (a['spec']==b['spec'])==(axis=='syntax'),'Invalid design pair')
            yield dict(axis=axis,trials=[a['trial'],b['trial']],
                       comparable=all('signature' in d for d in (x,y)),
                       both_correct=a['reward']==b['reward']==1,
                       same_signature='signature' in x and x['signature']==y.get('signature'))


def review(pins):
    selected = {}
    evidence = list(consume.authenticated(ROOT/'vcs.jsonl',pins['vcs']))
    for (info,_,_),result in zip(host_industry.examples(ROOT,pins),evidence,strict=True):
        require(info.items()<=result.items() and all(result[k+'_exit']==0 and
            result[k+'_seconds']>0 and len(result[k+'_sha256'])==64 for k in ('compile','run')),
            'Changed industrial evidence')
        host_industry.verify(info,result)
        for item in info['members']:
            require(item['trial'] not in selected,'Duplicate industrial check')
            selected[item['trial']] = item['source']
    return selected,evidence


def history(snapshot):
    seen = set()
    prior_files = set()
    meta,groups = registry.batches(snapshot)
    for group in groups:
        docs = consume.authenticated(registry.ROOT/group['file'],group['sha256'])
        for values,d in zip(group['rows'],docs,strict=True):
            r = dict(zip(registry.FIELDS,values,strict=True))
            registry.check(r,d)
            if r['industrial_check']:
                prior_files.add(d['audit']['source'])
            seen.update(q['response']['id'] for q in d['calls'])
    require(len(seen)==meta['resources']['requests'],'Earlier response mismatch')
    return seen,meta,prior_files


def collect(pins):
    entries = wave.index()
    seen,meta,prior_files = history('capture')
    rows,meters = [],[]
    for ref,jobs in study.sample_release.batches(ROOT,pins,list(wave.blocks(entries))):
        batch,meter = sample_wave.batch(ROOT/'sessions',ref,jobs,seen,entries,None)
        meters.append(dict(meter,batch=ref['batch']))
        for r,j in zip(batch,jobs,strict=True):
            rows.append(dict(r,batch=ref['batch'],window=ref['batch'],phase='V',panel='host',
                component='collector-v1',study_role='host_assertions',rule=j['rule'],
                current_reward=r['reward'],current_repair=r['repair'],parent_trial=None,
                eligibility=dict(outside_panels=False,reason='decoded_obligations_research_only')))
    for r,(j,d) in zip(rows,study.documents(ROOT,entries,pins,wave),strict=True):
        require(r['trial']==j['trial'],'Trial drift')
        r['cross'] = replay(entries[j['config']][3],d)
    return rows,meters,meta,prior_files


def merge(rows,meta,prior_files,pins,cost):
    checked,vcs = review(pins)
    require(checked=={r['trial']:r['source'] for r in rows if r['reward'] is not None},
            'Industrial coverage differs')
    meta['industry']['host_controls_separate'] = len(list(read(wave.EVIDENCE)))
    yield from append_index(rows,meta,prior_files,pins,cost,checked,vcs,ROOT,previous.PIN)


def append_index(rows,meta,prior_files,pins,cost,checked,vcs,folder,prior_pin):
    resources = meta['resources']
    resources['dispatches'] += cost['requests']
    for k in resources.keys() & cost.keys():
        resources[k] += cost[k]
    ind = meta['industry']
    ind['checked'] += len(checked)
    ind['submissions'] += sum(r['submitted'] for r in rows)
    ind['distinct'] = len(prior_files | set(checked.values()))
    for tool,key in [('VCS','compile'),('simv','run')]:
        z = ind['tools'][tool]
        # Preserve the frozen order of floating-point sums for historical receipts.
        jobs = [r for r in vcs if key+'_exit' in r]
        z['jobs'] += len(jobs)
        z['seconds'] += sum(r[key+'_seconds'] for r in jobs)
        z['nonzero_exit'] += sum(r[key+'_exit']!=0 for r in jobs)
    yield dict(meta,prior=prior_pin)
    for ref in consume.authenticated(folder/'batches.jsonl',pins['batches']):
        path = folder/'sessions'/ref['batch']/'records.jsonl'
        block = []
        for r in rows:
            if r['batch']==ref['batch']:
                item = dict(r,outside_panels=False,industrial_check=r['trial'] in checked)
                block.append([item[k] for k in registry.FIELDS])
        yield dict(file=path.relative_to(registry.ROOT).as_posix(),sha256=digest(path),rows=block)


def integrate(rows,paths,out,*,folder=ROOT,name='swd',archives=(previous,)):
    root,events,codec,*rest = paths
    n = 6+len(archives)
    require(len(rest)==2*n+1,'Missing ledgers or identities')
    ledgers,sources = rest[:n],rest[n:]
    old,links = capture_links.inputs(root,ledgers[:6],events)
    capture = []
    for path,archive in zip(ledgers[6:],archives,strict=True):
        earlier = consume.single(archive.table('integration'))
        capture.extend(consume.authenticated(path,earlier['ledger']))
    for r in capture:
        for h in (r['source'],r['spec'],r['initial'],*(e['source'] for e in r['cross']['edits'])):
            if h:
                links[h].add(r['joint'])
    family = {r['joint'] for r in old+capture if r.get('family')==name and r.get('joint')}
    for r in rows:
        require(r['family']==name,'Mixed families')
        hashes = [r['source'],r['spec'],r['initial'],*(e['source'] for e in r['cross']['edits'])]
        r['artifact_links'] = sorted({g for h in hashes if h for g in links.get(h,())})
        require(set(r['artifact_links'])<=family,'Joint closure required')
        r['joint'] = consume.single(family)
    from . import sample_data,sample_release,production_diagnosis,stream_delivery,probe_results,stop_results
    hashes = [sample_data.HISTORY,sample_data.INCREMENT,sample_release.table('integration')['identities']]
    hashes.extend(consume.single(m.table('integration'))['identities']
                  for m in (production_diagnosis,stream_delivery,probe_results,stop_results,*archives))
    identities = [i for path,h in zip(sources,hashes,strict=True) for i in consume.authenticated(path,h)]
    new = list(clock_delivery.identities(rows,folder/'sessions',semantics.chatml(codec)))
    overlap = {k:len({r[k] for r in new if k in r} & {r[k] for r in identities if k in r})
               for k in (*diversity.INPUTS,*diversity.OUTPUTS,'initial','spec','delivery')}
    scope = list(capture_links.expansion(root,capture+rows))
    combined = [x for f in ledgers[:6] for x in read(f)]+capture+rows
    return scope,dict(census=clock_delivery.merged(root,combined),overlap=overlap,
        ledger=freeze(out/'ledger.jsonl',rows),identities=freeze(out/'identities.jsonl',new),
        new=diversity.counts(new),correct=diversity.counts([i for i in new if i['reward']==1]),
        joined=diversity.report(identities+new),
        gaps=Counter(k for r in scope for k in r['now']))


def build(pins,out,paths=None):
    require(pins['plan']==PLAN and pins['prior']==previous.PIN,'Changed study')
    out.mkdir(parents=True,exist_ok=False)
    rows,meters,meta,prior_files = collect(pins)
    cost = study.cost(rows,meters)
    pairs = list(paired(rows))
    summary = dict(cost=cost,total=sample_metrics.counts(rows),
                   pairs={axis:Counter(k for p in pairs if p['axis']==axis
                         for k in ('comparable','both_correct','same_signature') if p[k])
                          for axis in ('spec','syntax')},
                   success_signatures=len({r['cross']['final']['signature'] for r in rows
                                           if r['reward']==1}))
    for field in ('rule','origin'):
        summary[field] = {k:sample_metrics.counts([r for r in rows if r[field]==k])
                          for k in sorted({r[field] for r in rows})}
    result = {}
    def save(k,items):
        result[k] = freeze(out/(k+'.jsonl'),items)
    save('summary',[summary])
    save('pairs',pairs)
    save('meters',meters)
    save('effects',[dict(trial=r['trial'],**r['cross']) for r in rows])
    if paths:
        scope,joined = integrate(rows,paths,out)
        save('scope',scope)
        save('integration',[joined])
        save('index',merge(rows,meta,prior_files,pins,cost))
    else:
        review(pins)
    return result


if __name__=='__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--join',type=Path,nargs=18,metavar='PATH')
    args = parser.parse_args()
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    actual = build(pins,args.out,args.join)
    require(actual.items()<=pins.items(),'Rebuild mismatch')
    print(json.dumps(actual))
