"""Research-only extension of the channel-change snapshot. No automatic training admissions."""
from collections import Counter, defaultdict
import json

from research.phase_iv6.coverage import digest, freeze, read, require
from . import clock_metrics as metrics, clock_wave as wave, consume, diversity, snapshots


def bind(root, rows):
    """Retain the existing conservative component, including cross-family links."""
    previous = list(consume.rows(root, snapshots.CHANNELS.current))
    trials = {r['trial']:r for r in previous if r['phase']=='V'}
    inputs = {(r['spec'],r['initial']) for r in trials.values()}
    parents = defaultdict(set)
    artifacts = defaultdict(set)
    for r in previous:
        if r.get('joint'):
            if r['phase']=='V':
                parents[r['task']].add(r['joint'])
            for k in ('source','initial'):
                if r.get(k):
                    artifacts[r[k]].add(r['joint'])
    index = {i['key']:p[-1] for i, _, p in wave.clocked_entry.qualified(channels=True).catalog()}
    old = {r['trial'] for r in previous}
    for r in rows:
        meta, engine, device, _, _ = index[r['problem']]
        t = r['trial']
        require(t not in old and r['task']=='clock_'+device.name and r['initial']==meta['initial'],
                'Duplicate launch or wrong ancestor')
        require((r['spec'],r['initial']) not in inputs, 'Repeated historical input')
        old.add(t)
        groups = parents[device.name] | artifacts[r['source']] | artifacts[r['initial']]
        if meta['parent']:
            parent = trials[meta['parent']]
            require(parent['source']==r['initial'] and parent['reward']==0, 'Changed draft provenance')
            groups.add(parent['joint'])
        require(len(groups)==1, 'Rebuild joint closure before adding a new source edge')
        yield dict(r, joint=next(iter(groups)), parent_trial=meta['parent'], component=engine.stem,
                   phase='V', study_role='paired_diagnostic', window=r['batch'],
                   current_reward=r['reward'], current_repair=r['repair'],
                   eligibility=dict(outside_panels=False, reason='shared_starter_research_only'))


def data(root, folder, refs, cross, prefix):
    rows, meters = [], []
    for records, stats in wave.history(folder, refs, prefix):
        key = records[0]['batch']
        for r, x in zip(records, read(cross/(key+'.jsonl')), strict=True):
            require(all(x[k]==r[k] for k in ('batch','wave','group','problem','config','trial',
                                             'family','activity','planned')), 'Unlinked cross-score')
            final = x['final']
            require((final is not None)==r['submitted'] and (not final or
                    final['source']==r['source'] and final['assigned']['reward']==r['reward']
                    and final['assigned']['category']==r['category']), 'Changed delivery')
            rows.append(dict(r,cross=x))
        meters.append(dict(stats,batch=key))
    return list(bind(root, rows)), meters


def identities(rows, folder, encode):
    for name, cohort in metrics.grouped(rows,'batch').items():
        for r, doc in zip(cohort, read(folder/name/'records.jsonl'), strict=True):
            yield diversity.identify(r,doc,encode)


def label(record, key='reward'):
    if key not in record:
        return 'unknown'
    value = record[key]
    require(value in (0,1,None) and not isinstance(value,bool), 'Invalid reward')
    return 'null' if value is None else str(int(value))


def merged(root, rows):
    baseline, _ = snapshots.CHANNELS.validate()
    old = list(consume.rows(root, snapshots.CHANNELS.current))
    require(len(old)==baseline['counts']['records'], 'Missing history')
    added = list(rows)
    records = old+added
    require(len({(x['phase'],x['trial']) for x in records})==len(records),'Duplicate identity')
    joint = Counter(x['joint'] for x in records if x.get('joint'))
    current = [x for x in records if x['phase']=='V']
    return dict(records=len(records), reviewed=sum(x['reviewed'] for x in records),
                raw=Counter(label(x) for x in records),
                linked=sum(joint.values()), groups=len(joint), largest=max(joint.values()),
                stage=len(current), stage_reviewed=sum(x['reviewed'] for x in current),
                raw_stage=Counter(label(x) for x in current),
                stage_submitted=sum(x['submitted'] for x in current),
                current_stage=Counter(label(x,'current_reward') for x in current),
                repairs=sum(x['current_repair'] for x in current),
                current_files=len({x['source'] for x in current if x['current_reward']==1}),
                requests=sum(x['requests'] for x in current), tokens=sum(x['tokens'] for x in current))


def collisions(ids, prior):
    """Token overlap in the pinned consumer format. Model API token identities remain unknown."""
    old = snapshots.CHANNELS
    summary = consume.single(consume.authenticated(old.directory/'diversity.jsonl',
              '9ba72559e79ed92487a0f894451e1dd235c70f60f3855b1283c9d9271f576b2c'))
    require(summary['root']==old.current, 'Wrong tokenizer scope')
    history = list(consume.authenticated(prior, summary['identities']))
    present = {r['trial'] for r in history}
    require(not any(r['trial'] in present or r['eligibility'] for r in ids), 'Diagnostic leak')
    combined = history+ids
    stats = diversity.report(combined)
    overlaps = {}
    for k in (*diversity.INPUTS,*diversity.OUTPUTS,'initial','spec','delivery'):
        old_keys = {d[k] for d in history if k in d}
        overlaps[k] = len({d[k] for d in ids if k in d} & old_keys)
    return dict(new=diversity.counts(ids), submitted_tokens=sum(x.get('answer',0) for x in ids),
                intersect=overlaps, standard_links=sum(x['panel_collision'] for x in ids),
                combined=stats)


def report(root, folder, refs, cross, prefix, out, codec=None, prior=None):
    refs = list(refs)
    rows, meters = data(root, folder, refs, cross, prefix)
    out.mkdir(parents=True)
    stats = metrics.aggregate(rows)
    totals = {k:sum(m[k] for m in meters) for k in ('requests','tokens','output','cache',
          'peak_estimate_micro_cny','undiscounted_micro_cny','grade_s','request_s','elapsed')}
    require(all(totals[k]==stats[k] for k in ('requests','tokens','output','cache')), 'Meter drift')
    totals['server_epoch'] = [min(m['server_epoch'][0] for m in meters),
                              max(m['server_epoch'][1] for m in meters)]
    summary = dict(parent=snapshots.CHANNELS.current, schedule=wave.PLAN,
                   response_ids=disjoint(folder,refs), ledger=freeze(out/'ledger.jsonl',rows), paired=freeze(out/'paired.jsonl',metrics.links(rows)),
                   meters=freeze(out/'meters.jsonl',meters), cost=totals, results=stats, census=merged(root,rows))
    require((codec is None)==(prior is None), 'Supply both vocabulary and previous identities')
    if codec is not None:
        ids = list(identities(rows,folder,wave.sem.chatml(codec)))
        stats = collisions(ids,prior)
        print(freeze(out/'collisions.jsonl',[dict(stats, identities=freeze(out/'identities.jsonl',ids))]))
    print(freeze(out/'summary.jsonl',[summary]))


def disjoint(folder, refs):
    """Scan the preceding projection manifests, not just the new response IDs."""
    old = snapshots.CHANNELS
    scope = old.validate()[0]['scope'].copy()
    base = old.development.parent.parent
    scope.update(manifest=old.development.name,
                 formal_index=snapshots.release.FORMAL.relative_to(base),
                 extra_index=snapshots.release.EXTRA.relative_to(base))
    seen = {x['response']['id'] for _, d in diversity.documents(base, scope) for x in d['calls']}
    before = len(seen)
    for ref in refs:
        path = folder/ref['batch']
        seal = path/'seal.json'
        require(digest(seal)==ref['seal'], 'Changed seal')
        for doc in consume.authenticated(path/'records.jsonl', json.loads(seal.read_bytes())['evidence']):
            for call in doc['calls']:
                key = call['response']['id']
                require(key and key not in seen, 'Repeated model response')
                seen.add(key)
    return dict(prior_unique=before,added=len(seen)-before)
