"""Reconcile the initial obligations with verdict revisions and report gap turnover."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from research.phase_iv6.coverage import require,freeze,digest
from . import atlas,catalog,consume,product,withdrawal


def rates(rows):
    n = len(rows)
    passed = sum(r['current_reward']==1 for r in rows)
    failed = sum(r['current_reward']==0 for r in rows)
    binary = passed+failed
    submitted = sum(r['submitted'] for r in rows)
    require(binary<=submitted<=n and all(r['current_reward'] in (0,1,None) and
            (r['submitted'] or r['current_reward'] is None) for r in rows),'Unsubmitted reward')
    return dict(launches=n,reviewed=sum(r['reviewed'] for r in rows),submitted=submitted,
                binary=binary,success=passed,failed=failed,null=n-binary,
                unsubmitted=n-submitted,submitted_null=submitted-binary,
                raw_success=sum(r['reward']==1 for r in rows),repairs=sum(r['current_repair'] for r in rows),
                untested=sum(bool(r['untested']) for r in rows),tokens=sum(r['tokens'] for r in rows),
                requests=sum(r['requests'] for r in rows),retained_files=len({
                    r['source'] for r in rows if r['current_reward']==1}),
                configs=len({r['config'] for r in rows}),groups=len({r['joint'] for r in rows}),
                per_start=passed/n if n else None,per_binary=passed/binary if binary else None)


def transitions(root,meta,added):
    init = consume.authenticated(atlas.DATA/'original.jsonl',atlas.ORIGINAL)
    current = consume.authenticated(root/'requirements.jsonl',meta['files']['requirements'])
    lookup = {r['trial']:r for r in added}
    seen = set()
    for a,b in zip(init,current,strict=True):
        i = a['id']
        require(i not in seen and i==b['id'] and a['gaps']==b['before'] and
                all(a[k]==b[k] for k in ('activity','families','obligation','domain')),'Changed obligation')
        seen.add(i)
        initial,now = set(a['gaps']),set(b['gaps'])
        wave = [lookup[t] for t in b['trials']]
        require(len(wave)==len(set(b['trials'])) and
                len(wave)+a['history']['records']==b['history']['records'] and
                sorted({r['config'] for r in wave})==b['configurations'],'Membership mismatch')
        yield dict(id=i,obligation=a['obligation'],activity=a['activity'],domain=a['domain'],
                   cleared=sorted(initial-now),open=sorted(initial&now),exposed=sorted(now-initial),
                   previous=a['current_entry_evidence']['records'],current=b['current_entry_evidence']['records'],
                   trials=b['trials'],new=rates(wave))
    require(len(seen)==91,'Incomplete intake')


def followup(rows):
    from . import supplement
    frozen = list(supplement.cells([r for r in rows if r['phase']!='V']))
    require(len(frozen)==107,'Wrong historical deficit set')
    by_trial = {r['trial']:r for r in rows}
    repeats = {r['config']:r for r in rows if r['phase']=='V' and r['trial'].startswith('repeat-')}
    for cell in frozen:
        group = [by_trial[t] for t in cell['trials'] if by_trial[t]['reviewed']]
        require(len(group)==cell['completed']==2,'Not a two-start service cell')
        obs = repeats.pop(cell['config'],None)
        if obs:
            require(obs['parent_trial'] in cell['trials'] and
                    all(r['activity']==obs['activity'] for r in group),'Wrong prior activity')
            require(all(r[k]==obs[k] for r in group for k in
                        ('provider','model','spec','initial','verifier','feedback','limits','config')),
                    'Not the same service condition')
        rewards = [r['reward'] for r in group]
        yield dict(cell,trial=obs and obs['trial'],prior=rewards,result=obs and obs['current_reward'],
                   reviewed=bool(obs and obs['reviewed']),prior_equal=rewards[0]==rewards[1])
    require(not repeats,'Unregistered follow-up')


def build(root,pin,out):
    summary = consume.single(consume.authenticated(root/'summary.jsonl',pin))
    require(summary['revision'] in (withdrawal.VERSION,'control-boundaries-v4','channel-change-v5'),'Unrecognized verdict revision')
    rows = list(consume.rows(root,pin))
    added = [r for r in rows if r['phase']=='V']
    require(len({r['trial'] for r in rows})==len(rows),'Non-unique ledger')
    overall = rates(added)
    for k,x in overall.items():
        if k in summary['current']:
            require(x==summary['current'][k],'Independent mismatch: '+k)
    require(overall['repairs']==summary['current']['repair'] and
            overall['launches']==summary['current']['records'] and
            overall['requests']==sum(b['requests'] for b in summary['resources'].values()),'Count drift')
    require(product.usage([r['eligibility'] for r in rows])==summary['all_views'],'Usage drift')
    gaps = list(transitions(root,summary,added))
    moves = {k:Counter(v for r in gaps for v in r[k]) for k in ('cleared','open','exposed')}
    require(moves['cleared']+moves['open']==summary['original'] and
            moves['open']+moves['exposed']==summary['remaining'],'Gap mismatch')
    confirmations = list(followup(rows))
    reports = {}
    for k in ('study_role','component','domain','family','activity','origin','file','capability','feedback'):
        groups = defaultdict(list)
        for r in added:
            groups[r[k]].append(r)
        reports[k] = {name:rates(group) for name,group in groups.items()}
    launches = Counter(r['config'] for r in added if r['reviewed'])
    entries = catalog.inventory()
    extended = catalog.extended_inventory()
    out.mkdir(parents=True)
    coverage = freeze(out/'obligations.jsonl',gaps)
    repeats = freeze(out/'confirmations.jsonl',confirmations)
    return freeze(out/'summary.jsonl',[dict(root=pin,global_counts=summary['counts'],overall=overall,
            confirmations=repeats,confirmed=sum(r['reviewed'] for r in confirmations),moves=moves,
            obligations=coverage,axes=reports,
            reviewed_extended=Counter(launches[r["config"]] for r in extended),
            reviewed_per_catalog_config=Counter(launches[r['config']] for r in entries))])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--sha256',required=True)
    a = cli.parse_args()
    print(build(a.root,a.sha256,a.out))
