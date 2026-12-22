"""Replay the ownership study and reconcile the four separate evidence increments."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path

from research.phase_iv6.coverage import freeze, require
from . import (clock_delivery, clock_release, consume, diversity, production_diagnosis as diagnosis,
               production_results as base, sample_coverage, sample_data, sample_release, semantics, snapshots,
               stream_replay as flow, stream_wave as wave)

ROOT = flow.DATA
PIN = '82caeba1a85cd398c189d23f83d665d4e10937f664f53890bc0dfc904223c80f'


def previous():
    seen = base.verify_prior()
    pins = base.manifest()
    for folder,module,ref in ((base.DATA,base.wave,pins),
                              (base.DATA/'compact',base.compact,pins['compact']),
                              (diagnosis.ROOT,base.support,diagnosis.manifest())):
        for _,d in base.documents(folder,module.index(),ref,module):
            for call in d['calls']:
                key = call['response']['id']
                require(key and key not in seen,'Unlinked earlier response')
                seen.add(key)
    return seen


def integrate(rows,root,clock,samples,tests,out,codec,history,increment,prior,programs,*,followup=None,probes=None):
    info = consume.single(diagnosis.table('integration'))
    samples_pin = sample_release.table('integration')
    earlier = [*consume.authenticated(clock,consume.single(clock_release.table('summary'))['ledger']),
               *consume.authenticated(samples,samples_pin['ledger']),
               *consume.authenticated(tests,info['ledger'])]
    require(clock_delivery.merged(root,earlier)==info['census'],'Prior totals changed')
    old = [*consume.authenticated(history,sample_data.HISTORY),
           *consume.authenticated(increment,sample_data.INCREMENT),
           *consume.authenticated(prior,samples_pin['identities']),
           *consume.authenticated(programs,info['identities'])]
    folder = ROOT
    if followup:
        flow_ledger,flow_ids,folder = followup
        last = consume.single(table('integration'))
        earlier.extend(consume.authenticated(flow_ledger,last['ledger']))
        old.extend(consume.authenticated(flow_ids,last['identities']))
        require(clock_delivery.merged(root,earlier)==last['census'],'Earlier increment drift')
    if probes:
        from . import probe_results
        require(followup is not None,'Missing predecessor')
        ledger,ids = probes
        last = consume.single(probe_results.table('integration'))
        earlier.extend(consume.authenticated(ledger,last['ledger']))
        old.extend(consume.authenticated(ids,last['identities']))
        require(clock_delivery.merged(root,earlier)==last['census'],'Lost diagnostic cohort')
    parents = {}
    edges = defaultdict(set)
    for row in [*consume.rows(root,snapshots.CHANNELS.current),*earlier]:
        if row['phase']=='V':
            parents[row['trial']] = row
        for field in ('source','initial'):
            if row.get(field):
                edges[row[field]].add(row.get('joint') or 'unknown')
    groups = set()
    for row in rows:
        row['artifact_links'] = {k:sorted(edges.get(row.get(k),())) for k in ('source','initial')}
        groups.update(link for links in row['artifact_links'].values()
                      for link in links if link!='unknown')
        for trial in row.get('study_parents',()):
            parent = parents[trial]
            require(parent['stem']=='adaptive' and parent['reward']!=1,'Changed parent experiment')
            groups.add(parent['joint'])
        for trial,source in row.get('fault_parents',{}).items():
            parent = parents[trial]
            require(parent['source']==source and parent['reward']==0,'Invalid fault origin')
            groups.add(parent['joint'])
    # Shared devices in the first study. All subsequent probe pairs share
    # one blank artifact and connect to the archived fault parents.
    if followup:
        require(len(groups)==1,'Missing antecedent')
    require(len(groups)<=1,'Recompute prior components before publishing any merge')
    for row in rows:
        row['joint'] = next(iter(groups),'stream-ownership-1')
    new = list(clock_delivery.identities(rows,folder/'sessions',semantics.chatml(codec)))
    overlaps = {k:len({r[k] for r in new if k in r} & {r[k] for r in old if k in r})
                for k in (*diversity.INPUTS,*diversity.OUTPUTS,'initial','spec','delivery')}
    matrix = list(sample_coverage.bridge(root,[],earlier+rows))
    extended = extensions(earlier+rows)
    return dict(overlaps=overlaps,new=diversity.counts(new),joined=diversity.report(old+new),
                requirements=freeze(out/'requirements.jsonl',matrix),
                extensions=freeze(out/'extensions.jsonl',extended),
                ledger=freeze(out/'ledger.jsonl',rows),identities=freeze(out/'identities.jsonl',new),
                census=clock_delivery.merged(root,earlier+rows))


def extensions(rows):
    # Experimental duties remain separate from the formal 91 even when the
    # mechanism (e.g. state retention) also occurs in an earlier design.
    cells = defaultdict(list)
    for row in rows:
        cells[row['component'],row['family'],row['activity'],row['origin']].append(row)
    require(sum(map(len,cells.values()))==len(rows),'Nonexclusive extension map')
    for (component,family,activity,origin),block in sorted(cells.items()):
        yield dict(component=component,family=family,activity=activity,origin=origin,
                   research_only=True,submitted=sum(r['submitted'] for r in block),
                   repair=sum(r['current_repair'] for r in block),
                   tokens=sum(r['tokens'] for r in block),
                   **sample_coverage.stats(block))


def build(out,pins,prefix):
    out.mkdir(parents=True,exist_ok=False)
    require(pins['prior']==diagnosis.PIN,'Unknown prior product')
    rows,meters = flow.audit(ROOT,pins,prefix,previous())
    stats = flow.report(rows,out,meters)
    stats['transfer'] = {k:Counter('other' if r['other_matches'] else
                         'assigned' if r['reward']==1 else 'neither'
                         for r in rows if 'other_matches' in r and r['origin']==k)
                         for k in flow.stream_audit.design.STARTS}
    stats['submitted_probes'] = Counter(
        (str(r['cross']['final']['assigned'].get('coverage',{}).get('predicted'))+'/'
         +str(r['cross']['final']['assigned'].get('coverage',{}).get('separated')))
        for r in rows if r['stem']=='probes' and r['submitted'])
    return rows,stats


def manifest():
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    require(pins['plan']==flow.PLAN and pins['prior']==diagnosis.PIN,'Wrong registry')
    return pins


def table(name):
    if name in ('requirements','extensions'):
        return consume.authenticated(ROOT/(name+'.jsonl'),consume.single(table('integration'))[name])
    require(name in ('summary','triplets','integration','industry'),'Unknown evidence')
    return consume.authenticated(ROOT/(name+'.jsonl'),manifest()[name])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('summary')
    sub.add_parser('trace').add_argument('trial')
    cli = sub.add_parser('build')
    cli.add_argument('out',type=Path)
    cli.add_argument('prefix',type=Path)
    cli.add_argument('--join',type=Path,nargs=9,
                     metavar=('ROOT','CLOCK','SAMPLES','TESTS','CODEC','HISTORY','INCREMENT','PRIOR','PROGRAMS'))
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
                stats['triplets']==pins['triplets'],'Results changed')
        require(freeze(args.out/'industry.jsonl',[flow.industrial(ROOT,pins,args.prefix)])==
                pins['industry'],'Changed industrial replay')
        if args.join:
            data = integrate(rows,*args.join[:4],args.out,*args.join[4:])
            require(freeze(args.out/'integration.jsonl',[data])==pins['integration'],
                    'Ledger drift')
