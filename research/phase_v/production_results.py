"""Audit program and retest deliveries against observed histories and shortest witnesses."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import digest, freeze, read, require
from . import (clock_delivery, clock_release, consume, diversity, production_review as review,
               production_shrink as compact, production_support as support, production_wave as wave,
               sample_data, sample_metrics, sample_release, sample_wave,
               semantics, snapshots)

DATA = wave.production_entry.DATA/'study'
PLAN = '5e83679dd77da33abf0c3b309ca2a4f6362e9ac2251e53ce377dc6d966ebc056'
COMPACT_PLAN = '3dc6ba9b93168eb46c42396d809c20e633bdb3798b46ee90b619f8573e77ddea'
SUPPORT_PLAN = 'c6423154def9614bf43f26331be96967daed364aaf8d740e0266610109545020'
PIN = '88a9e697d87457f1e80c6e951fbceaa7a05720aff1b7c31f1e07bfd7288206cf'


def documents(folder,entries,pins,module=wave):
    blocks = list(module.blocks(entries))
    for ref,jobs in sample_release.batches(folder,pins,blocks):
        path = folder/'sessions'/ref['batch']
        require(digest(path/'seal.json')==ref['seal'],'Changed seal')
        evidence = json.loads((path/'seal.json').read_bytes())['evidence']
        docs = consume.authenticated(path/'records.jsonl',evidence)
        for j,d in zip(jobs,docs,strict=True):
            require(d['slot']==dict(j['slot'],trial=j['trial']), 'Wrong session')
            yield j,d


def revise(job,text,prefix,simulate):
    r = review.inspect(job,text)
    result = dict(source=fingerprint(text),assigned={k:v for k,v in r.items() if k!='samples'})
    if 'samples' in r:
        result['behavior'] = semantics.key(job.family,r['samples'])
        if simulate:
            material,rtl = review.bench(job,text)
            review.verify.simulate(material,rtl,prefix)
    return result


def revisions(job,doc,prefix,simulate):
    edits = [dict(revise(job,s['action']['content'],prefix,simulate),action=s['action_index'])
             for s in doc['trace'] if s['executed'] and s['action']['tool']=='edit']
    final = revise(job,doc['submission'],prefix,simulate) if 'submission' in doc else None
    if final:
        expected = final['assigned']
        verdict = doc['audit']
        require(final['source']==verdict['source'] and expected['reward']==verdict['reward'] and
                (not edits or edits[-1]['source']==final['source']), 'Unconfirmed terminal')
    return dict(trial=doc['slot']['trial'],edits=edits,final=final)


def examples(folder,entries,pins,prefix):
    """Earliest valid program per paired problem plus uncovered family/arm/outcome cells."""
    pairs,results = set(),set()
    for j,d in documents(folder,entries,pins):
        reward = d['audit']['reward']
        cell = (j['family'],j['role'],j['arm'],reward)
        if reward is None or (j['pair'] in pairs and cell in results):
            continue
        pairs.add(j['pair'])
        results.add(cell)
        job = entries[j['config']][3]
        source = d['submission']
        require(fingerprint(source)==d['audit']['source'] and
                review.inspect(job,source)['reward']==reward,'Changed stimulus')
        mat,rtl = review.bench(job,source)
        expected = review.verify.simulate(mat,rtl,prefix)
        info = dict(task=job.name,trial=j['trial'],control=j['trial'],delivery=fingerprint(source),
                    source=fingerprint(rtl),bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                    length=mat[2],expect=observation(expected))
        yield info,mat,rtl


def verify(info,r):
    require(observation(r)==info['expect']==dict(status='pass',observations=info['length']) and
            all(r[k+'_exit']==0 and r[k+'_seconds']>0 and len(r[k+'_sha256'])==64
                for k in ('compile','run')),'Invalid industrial replay')


def verify_prior():
    seen = sample_release.history_ids()
    pins = sample_release.manifest()
    for name in sample_release.PANELS:
        folder = sample_release.ROOT/name
        for ref,_ in sample_release.batches(folder,pins['panels'][name],sample_release.design(name)[1]):
            path = folder/'sessions'/ref['batch']
            require(digest(path/'seal.json')==ref['seal'],'Changed earlier records')
            seal = json.loads((path/'seal.json').read_bytes())
            for doc in consume.authenticated(path/'records.jsonl',seal['evidence']):
                for call in doc['calls']:
                    uid = call['response']['id']
                    require(uid and uid not in seen,'Duplicate response')
                    seen.add(uid)
    return seen


def audit(folder,pins,prefix,simulate,seen,module):
    entries = module.index()
    require(pins['plan']=={wave:PLAN,compact:COMPACT_PLAN,support:SUPPORT_PLAN}[module],
            'Not the registered cohort')
    initial = len(seen)
    rows,meters = [],[]
    for ref,jobs in sample_release.batches(folder,pins,list(module.blocks(entries))):
        block,cost = sample_wave.batch(folder/'sessions',ref,jobs,seen,entries,prefix)
        meters.append(dict(cost,batch=ref['batch']))
        for r,j in zip(block,jobs,strict=True):
            rows.append(dict(r,pair=j['pair'],arm=j['arm'],batch=ref['batch'],window=ref['batch'],
                             component='production_test',phase='V',panel=j['panel'],
                             current_reward=r['reward'],current_repair=r['repair'],
                             study_role='diagnostic_production_test',parent_trial=j['parent'] if module is compact else None,
                             eligibility=dict(outside_panels=False,reason='shared_test_design')))
    require(len(seen)-initial==sum(r['requests'] for r in rows),'Response count changed')
    for row,(j,d) in zip(rows,documents(folder,entries,pins,module),strict=True):
        require(row['trial']==j['trial'],'Wrong trial')
        device = entries[j['config']][3]
        x = revisions(device.base if module is compact else device,d,prefix,simulate)
        row['cross'] = dict(x,config=row['config'])
        for e in x['edits']:
            require(e['source']==d['trace'][e['action']-1]['observation']['source_sha256'],
                    'Revision mismatch')
    return rows,meters


def summary(rows):
    stats = sample_metrics.counts(rows)
    ends = [r['cross']['final'] for r in rows if r['submitted']]
    valid = [x['assigned'] for x in ends if x['assigned']['reward'] is not None]
    require(len(valid)==stats['correct']+stats['failed'],'Unlinked programs')
    steps = Counter()
    for r in rows:
        versions = [x['assigned'] for x in r['cross']['edits']]
        for left,right in zip(versions,versions[1:]):
            if left['reward'] is None or right['reward'] is None:
                continue
            before = set(map(tuple,left['separated_pairs']))
            after = set(map(tuple,right['separated_pairs']))
            steps['valid_transitions'] += 1
            steps['gain'] += int(bool(after-before))
            steps['loss'] += int(bool(before-after))
            steps['exchange'] += int(bool(after-before) and bool(before-after))
    return dict(stats,invalid=Counter(x['assigned']['invalid'] for x in ends if 'invalid' in x['assigned']),
                behaviors=len({x['behavior'] for x in ends if 'behavior' in x}),
                transitions=steps,obligations=Counter(
                    ('all' if x['coverage']['separated']==x['coverage']['required'] else 'miss')+
                    ('_short' if x['coverage']['within_budget'] else '_long')+
                    ('_groups_wrong' if not x['coverage'].get('groups_match',True) else '') for x in valid))


def pairs(rows):
    cells = defaultdict(dict)
    for r in rows:
        cell = cells[r['pair'],r['wave']]
        require(r['arm'] not in cell,'Repeated arm')
        cell[r['arm']] = r
    for sides in cells.values():
        left,right = ('blank','diagnose') if 'blank' in sides else ('warm','cold')
        if 'groups' in sides:
            left,right = 'groups','table'
        if 'infer' in sides:
            left,right = 'infer','given'
        a,b = sides[left],sides[right]
        require(len(sides)==2 and all(a[k]==b[k] for k in
            ('verifier','model','family','activity','limits','feedback','wave')) and
            (a['spec']==b['spec'])==(left=='blank') and
            (a['initial']==b['initial'])==(left in ('warm','infer','groups')) and
            a.get('parent_trial')==b.get('parent_trial'),'Mispaired test')
        passed = [r['arm'] for r in (a,b) if r['reward']==1]
        yield dict(family=a['family'],activity=a['activity'],pair=a['pair'],wave=a['wave'],
                   trials=[a['trial'],b['trial']],outcome='both' if len(passed)==2 else
                   passed[0] if passed else 'neither')


def repairs(rows,entries,folder,prefix,simulate):
    """Keep source links. A repair witness is not another model delivery."""
    for r in rows:
        end = r['cross']['final']
        if r['reward']!=0:
            continue
        facts = end['assigned']['coverage']
        if facts['separated']!=facts['required'] or facts['within_budget']:
            continue
        path = folder/'sessions'/r['batch']/'records.jsonl'
        source = consume.single(d['submission'] for d in read(path) if d['slot']['trial']==r['trial'])
        require(fingerprint(source)==r['source'],'Different parent')
        bank,item,_,p = entries[r['config']]
        revision = review.reduction(p,source)
        result = dict(trial=r['trial'],source=r['source'],config=r['config'],task=r['task'],
                      family=r['family'],minimum=end['assigned']['minimum'],
                      original=end['assigned']['length'],**revision)
        if 'keep' in revision:
            obj = json.loads(source)
            diagnostic = isinstance(p,review.retest.Log)
            sequence = obj[1] if diagnostic else obj
            short = [sequence[i] for i in revision['keep']]
            target = json.dumps([obj[0],short] if diagnostic else short,separators=(',',':'))+'\n'
            repaired = revise(p,target,prefix,simulate)
            require(repaired['assigned']['reward']==int(revision['status']=='deletion'),
                    'Wrong minimum subsequence')
            if simulate:
                grade = bank.engine.Grade(p,prefix)
                actual = sample_wave.grade(grade,type(grade).replay,target,item['file'])
                require(actual['reward']==repaired['assigned']['reward'] and
                        actual['coverage']==repaired['assigned']['coverage'],'Changed repair')
            result.update(revision=target,source_after=fingerprint(target),
                          score=repaired['assigned']['reward'])
        yield result


def results(folder,pins,out,prefix,simulate=False,seen=None):
    out.mkdir(parents=True,exist_ok=False)
    if seen is None:
        seen = verify_prior()
    rows,meters = audit(folder,pins,prefix,simulate,seen,wave)
    entries = wave.index()
    repaired = list(repairs(rows,entries,folder,prefix,simulate))
    paired = list(pairs(rows))
    require(len(paired)==105,'Unexpected number of contrasts')
    selected = list(compact.select(documents(folder,entries,pins),entries))
    require(selected==list(consume.authenticated(folder/'overruns.jsonl',compact.PIN)),
            'Not the first separating overrun per objective')
    extra,additional = audit(folder/'compact',pins['compact'],prefix,simulate,seen,compact)
    contrasts = list(pairs(extra))
    require(len(contrasts)==27,'Wrong number of length pairs')
    parents = {x['trial']:x for x in selected}
    bounds = {x['trial']:x['status'] for x in repaired}
    for r in extra:
        parent = parents[r['parent_trial']]
        require(r['initial']==parent['source'] and parent['task']==r['pair'],'Changed parent')
        r['bound'] = bounds[r['parent_trial']]
    stats = dict(all=summary(rows),deletion=Counter(x['status'] for x in repaired),
                 paired=freeze(out/'paired.jsonl',paired+contrasts),
                 repairs=freeze(out/'repairs.jsonl',repaired),
                 meters=freeze(out/'meters.jsonl',meters+additional),
                 compact=dict(all=summary(extra),pairs=Counter(x['outcome'] for x in contrasts)))
    for k in ('arm','bound','family','parent_trial'):
        stats['compact'][k] = {v:summary([r for r in extra if r[k]==v])
                               for v in sorted({r[k] for r in extra})}
    for k in ('activity','family','arm'):
        values = sorted({r[k] for r in rows})
        stats[k] = {value:summary([r for r in rows if r[k]==value]) for value in values}
    stats['comparisons'] = {k:Counter(x['outcome'] for x in paired if x['activity']==k)
                            for k in stats['activity']}
    stats['primary_cost'] = cost(rows,meters)
    stats['compact']['cost'] = cost(extra,additional)
    rows += extra
    stats['combined'] = summary(rows)
    stats['cost'] = cost(rows,meters+additional)
    return rows,stats


def cost(rows,meters):
    totals = {k:sum(m[k] for m in meters) for k in ('requests','tokens','cache','output',
              'request_s','grade_s','elapsed','undiscounted_micro_cny','peak_estimate_micro_cny')}
    require(all(totals[k]==sum(r[k] for r in rows) for k in ('requests','tokens','cache','output')),
            'Cost mismatch')
    totals['server_epoch'] = [min(m['server_epoch'][0] for m in meters),
                              max(m['server_epoch'][1] for m in meters)]
    return totals


def industrial(folder,pins,prefix):
    vcs = list(consume.authenticated(folder/'vcs.jsonl',pins['vcs']))
    for (info,_,_),r in zip(examples(folder,wave.index(),pins,prefix),vcs,strict=True):
        require(info.items()<=r.items(),'Changed industrial input')
        verify(info,r)
    return dict(trials=len(vcs),tasks=len({r['task'] for r in vcs}),
                deliveries=len({r['delivery'] for r in vcs}),
                compile_seconds=sum(r['compile_seconds'] for r in vcs),
                run_seconds=sum(r['run_seconds'] for r in vcs))


def integrate(rows,root,clock,samples,out,codec,history,increment,prior):
    info = sample_release.table('integration')
    prev = [*consume.authenticated(clock,consume.single(clock_release.table('summary'))['ledger']),
            *consume.authenticated(samples,info['ledger'])]
    require(clock_delivery.merged(root,prev)==info['census'],'Prior cohort drift')
    old = [*consume.rows(root,snapshots.CHANNELS.current),*prev]
    # Preserve the legacy missing lineage as unknown, and every known connection.
    edges = defaultdict(set)
    for old_row in old:
        for k in ('source','initial'):
            if old_row.get(k):
                edges[old_row[k]].add(old_row.get('joint'))
    groups = set()
    for r in rows:
        r['artifact_links'] = {k:sorted(v or 'unknown' for v in edges.get(r[k],()))
                               for k in ('source','initial')}
        groups.update(v for values in r['artifact_links'].values() for v in values if v!='unknown')
    require(len(groups)==1, 'Recompute historical closure before adding these tests')
    for r in rows:
        r['joint'], = groups
    codec = semantics.chatml(codec)
    new = [identity for panel,folder in [('production',DATA),('compact',DATA/'compact'),
                                         ('support',DATA/'support')]
           for identity in clock_delivery.identities([r for r in rows if r['panel']==panel],
                                                     folder/'sessions',codec)]
    require(len(new)==len(rows),'Missing identity')
    previous = [*consume.authenticated(history,sample_data.HISTORY),
                *consume.authenticated(increment,sample_data.INCREMENT),
                *consume.authenticated(prior,info['identities'])]
    overlaps = {k:len({r[k] for r in new if k in r} & {r[k] for r in previous if k in r})
                for k in (*diversity.INPUTS,*diversity.OUTPUTS,'initial','spec','delivery')}
    return dict(overlaps=overlaps,new=diversity.counts(new),joined=diversity.report(previous+new),
                ledger=freeze(out/'ledger.jsonl',rows),identities=freeze(out/'identities.jsonl',new),
                census=clock_delivery.merged(root,prev+rows))


def manifest():
    info = consume.single(consume.authenticated(DATA/'release.jsonl',PIN))
    require(info['plan']==PLAN,'Changed program study')
    return info


def table(name):
    require(name in ('results','integration','paired','repairs','industry'),'Unknown table')
    return consume.authenticated(DATA/(name+'.jsonl'),manifest()[name])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='command',required=True)
    commands.add_parser('summary')
    commands.add_parser('trace').add_argument('trial')
    build = commands.add_parser('build')
    build.add_argument('out',type=Path)
    build.add_argument('prefix',type=Path)
    build.add_argument('--simulate',action='store_true')
    build.add_argument('--join',type=Path,nargs=7,
                       metavar=('ROOT','CLOCK','SAMPLES','CODEC','HISTORY','INCREMENT','PRIOR'))
    a = cli.parse_args()
    pins = manifest()
    if a.command=='summary':
        print(json.dumps(dict(consume.single(table('results')),industry=consume.single(table('industry')),
                         census=consume.single(table('integration'))['census']),indent=2))
    elif a.command=='trace':
        module,path,meta = ((compact,DATA/'compact',pins['compact'])
                            if a.trial.startswith('compact-') else (wave,DATA,pins))
        print(json.dumps(consume.single(d for j,d in documents(path,module.index(),meta,module)
                                        if j['trial']==a.trial)))
    else:
        rows,stats = results(DATA,pins,a.out,a.prefix,a.simulate)
        require(freeze(a.out/'results.jsonl',[stats])==pins['results'] and
                stats['paired']==pins['paired'] and stats['repairs']==pins['repairs'],'Trial drift')
        if a.simulate:
            require(freeze(a.out/'industry.jsonl',[industrial(DATA,pins,a.prefix)])==pins['industry'],
                    'Industrial drift')
        if a.join:
            root,clock,samples,codec,history,increment,prior = a.join
            data = integrate(rows,root,clock,samples,a.out,codec,history,increment,prior)
            require(freeze(a.out/'integration.jsonl',[data])==pins['integration'],'Census drift')
