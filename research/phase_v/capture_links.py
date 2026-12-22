"""Explain which historical associations force a match before counting any new design."""
from collections import Counter,defaultdict
from research.phase_iv6.coverage import freeze,read,require
from . import (clock_delivery,consume,diversity,history,production_diagnosis,probe_results,registry,
               sample_coverage,sample_data,sample_release,semantics,snapshots,stop_results,stream_delivery)


def constraints(matrix,records):
    # Project what happens if every permitted family is sampled. This does
    # not bind a single new task to every alias. Existing trials sharing a
    # family name may still belong to more than one historical group.
    groups = defaultdict(set)
    for r in records:
        if r.get('joint'):
            groups[r['family']].add(r['joint'])
    for req in matrix:
        families = req['families']
        merged = []
        absent = []
        for name in families:
            links = set(groups[name])
            if not links:
                absent.append(name)
                continue
            kept = []
            for group in merged:
                if links & group:
                    links.update(group)
                else:
                    kept.append(group)
            merged = kept+[links]
        yield dict(id=req['id'],groups={f:sorted(groups[f]) for f in families},
                   family_ceiling=len(families),unlinked=absent,
                   single_label=len(families)==1,
                   all_labels_join_one=not absent and len(merged)==1,
                   open_second='no_second_confirmed_group' in req['remaining'])


def inputs(root,ledgers,events):
    rows = list(consume.rows(root,snapshots.CHANNELS.current))
    prior = registry.compiled([root,*ledgers])
    rows.extend(prior[sum(r['phase']=='V' for r in rows):])
    previous = {r['trial']:r for r in rows if r.get('joint')}
    require(len(previous)==sum(bool(r.get('joint')) for r in rows),'Ambiguous trial reference')
    versions = {r['trial']:r['edits'] for r in consume.authenticated(events,history.PIN)}
    for group in registry.batches()[1]:
        for d in consume.authenticated(registry.ROOT/group['file'],group['sha256']):
            trial = d['slot']['trial']
            require(trial not in versions,'Duplicate version trail')
            versions[trial] = history.edits(d)
    require(versions.keys()==previous.keys(),'Historical artifact coverage')
    labels = defaultdict(set)
    for trial,r in previous.items():
        for digest in [r.get('initial'),r.get('spec'),r.get('source'),*versions[trial]]:
            if digest:
                labels[digest].add(r['joint'])
    return rows,labels


def integrate(rows,folder,out,root,events,codec,ledgers,sources):
    history_rows,artifacts = inputs(root,ledgers,events)
    require(len(history_rows)==registry.report()['history']['records'],'History mismatch')
    hits = defaultdict(set)
    owners = defaultdict(set)
    for r in rows:
        files = [r['initial'],r['spec'],r.get('source'),*[x['source'] for x in r['cross']['edits']]]
        r['artifact_links'] = sorted({g for f in files if f for g in artifacts.get(f,())})
        r['family_links'] = sorted({x['joint'] for x in history_rows
                                    if x.get('joint') and x['family']==r['family']})
        hits[r['component']].update(r['artifact_links']+r['family_links'])
        for f in files:
            if f:
                owners[f].add(r['component'])
    require(all(len(g)==1 for g in owners.values()) and all(len(g)<=1 for g in hits.values()),
            'Recompute joint closure before any new merge')
    for r in rows:
        r['joint'] = next(iter(hits[r['component']]),'v/'+r['component'])
    info = [sample_data.HISTORY,sample_data.INCREMENT,sample_release.table('integration')['identities']]
    info.extend(consume.single(m.table('integration'))['identities']
                for m in (production_diagnosis,stream_delivery,probe_results,stop_results))
    old = [r for p,h in zip(sources,info,strict=True) for r in consume.authenticated(p,h)]
    new = list(clock_delivery.identities(rows,folder/'sessions',semantics.chatml(codec)))
    overlaps = {k:len({r[k] for r in new if k in r} & {r[k] for r in old if k in r})
                for k in (*diversity.INPUTS,*diversity.OUTPUTS,'initial','spec','delivery')}
    earlier = [r for path in ledgers for r in read(path)]
    records = earlier+rows
    matrix = list(sample_coverage.bridge(root,[],records))
    limits = list(constraints(matrix,history_rows))
    scope = list(expansion(root,rows))
    return dict(scope=freeze(out/"scope.jsonl",scope),gaps=Counter(k for x in scope for k in x["now"]),
                overlaps=overlaps,new=diversity.counts(new),joined=diversity.report(old+new),
                requirements=freeze(out/'requirements.jsonl',matrix),
                constraints=freeze(out/'constraints.jsonl',limits),
                ceilings=Counter('one_label' if x['single_label'] else 'already_connected'
                                 if x['all_labels_join_one'] else 'review_multiple_labels'
                                 for x in limits if x['open_second']),
                extensions=freeze(out/'extensions.jsonl',stream_delivery.extensions(records)),
                ledger=freeze(out/'ledger.jsonl',rows),identities=freeze(out/'identities.jsonl',new),
                census=clock_delivery.merged(root,records))


def expansion(root,rows):
    """Paired qualification comparison. Neither arm changes the released Standard panel."""
    from . import product
    old = list(consume.rows(root,snapshots.CHANNELS.current))
    previous = list(product.coverage(old,[r for r in old if r['phase']=='V']))
    added = []
    bases = dict(uart='rx_4x',queue='dual_event_ingress',swd='host_packet_collector')
    for r in rows:
        added.append(dict(r,base=bases[r['family']],status='open-study',
                          reward=r['current_reward'],candidate=False))
    trials = old+added
    current = product.coverage(trials,[r for r in trials if r['phase']=='V'])
    for ref,before,after in zip(stop_results.table('requirements'),previous,current,strict=True):
        require(ref['id']==before['id']==after['id'] and before['gaps']==ref['remaining']
                and before['current_entry_evidence']['records']==ref['prior_active']['records'],
                'Original coverage failed to reproduce')
        selected = set(after['trials'])-set(before['trials'])
        block = [r for r in added if r['trial'] in selected]
        left = set(before['gaps'])
        right = set(after['gaps'])
        yield dict(id=ref['id'],original=ref['original'],prior=sorted(left),now=sorted(right),
                   cleared=sorted(left-right),exposed=sorted(right-left),
                   prior_active=before['current_entry_evidence'],active=after['current_entry_evidence'],
                   additions=sample_coverage.stats(block),bases=sorted({r['base'] for r in block}))
