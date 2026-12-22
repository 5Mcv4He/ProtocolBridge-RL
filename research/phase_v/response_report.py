"""Reconcile response probes, scripted controls and industrial submission coverage."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import freeze, require
from . import consume, response_recheck, selection_industry, standard_faults
from .response_entry import DATA, BANK, gate
from .cancel_entry import BANK as CANCEL
from . import response_mechanism, cancel_gate

PINS = {
    'beat-open': '293f789af21fcee8d8837465d0d3d52b08c75b9ff70d5c284f184a75508269b3',
    'beat-vcs': 'cb9f5e0d1dd3b5a879872f04998c3d6090d9795eccf4caaaaf1566d751305a0d',
    'cancel-universe': 'a54d58e8d14b944329d55d7a490f7c740b8991403bc3ac66b2155aa45b4c3536',
    'maps': '244decf7a93e5d394c46cf686b6ae3418862330aa4b053aa0d22483708af0474',
    'misses': 'a068dad469f0db114de98890e693a05156d4e44566c1ae230e664d6331bd3deb',
    'universe': 'bffa415ff3e0a3055829b72c9183396fcaebe12e7d9d0ef59d680393fdc081c0',
    'choices': '557944e9a03decebe5f5c6fb557beafbd44deda2808665e3975d322b0af8b8ef',
    'transfer': '433513e81dd6f684aeed2fec758f65e0f09020b18f92d569c1fa93af727974ef',
    'samples-open': '31a4e2dbf6669a83ff1116325e7a92381ae3166f332cabd4fe59961b1e59ebdf',
    'samples-vcs': '8bba6b5c0c65026b3e2b983c63416c6ea2f5b6ae213a028e6c49dedf09b84a29',
    '../pin-faults/industry': '6930266c91494ccbc5590529d5d9ffd828b5dd59829837bab63b3c53955c7801',
    '../selection/industry': '815da6d8a0994ff7bbb4016c1b80afbd051ce4c99180632293b45da186d9a624',
    '../rule-review/industry': 'bb8c27d200a983e919d5c70db3f2fa7e70c33e24283acc11d1744fa3ef172b25',
    '../adaptive/vcs': '6422eb8e004f7f0e4d3016045c7538324d307d71f051885de4320644540b9bd5',
}


def load(name):
    return list(consume.authenticated(DATA/(name+'.jsonl'),PINS[name]))


def challenge(prefix=None):
    CANCEL.audit(prefix,replay=prefix is not None)
    programs = cancel_gate.design
    sets = {p.name:set(programs.solutions(p)) for p in programs.objects()}
    require(sum(map(len,sets.values()))==len(set.union(*sets.values())), 'Overlapping cancellation goals')
    overlap = []
    for job in gate.design.objects():
        for key,words in sets.items():
            common = words.intersection(gate.search.solutions(job))
            if common:
                overlap.append(dict(first=job.name,second=key,common=len(common)))
    left,right = load('beat-open'), load('beat-vcs')
    replay = response_mechanism.opened(prefix) if prefix else iter(left)
    for (info,_,_),a,b,c in zip(response_mechanism.jobs(),left,right,replay,strict=True):
        for r in (a,b,c):
            require(info.items()<=r.items(), 'Unbound progress experiment')
            response_mechanism.verify(info,r)
        require(a['panels']==c['panels'], 'Progress experiment drift')
    for a,b in zip(left[:4],left[4:],strict=True):
        require(a['panels']==b['panels'] and a['vectors']==b['vectors'], 'Implementation sensitivity')
    universe = load('cancel-universe')
    return dict(contracts={k:dict(minimum=len(next(iter(v))),count=len(v)) for k,v in sets.items()},
                shared=overlap,candidates=sum(x['checked'] for x in universe),
                legal=sum(x['legal'] for x in universe),events=Counter(v for w,v in programs.legal()))


def measurements(prefix=None):
    BANK.audit(prefix,replay=prefix is not None)
    for name in ('samples-open','samples-vcs'):
        load(name)
    response_recheck.audit(prefix)
    maps, misses = load('maps'), load('misses')
    raw, current, _ = standard_faults.reference.load()
    panel = {i['config'] for i in standard_faults.suite.roster()
             if i.get('bank') in standard_faults.catalog.CLOCKED}
    starts = [x for x in current if x['config'] in panel]
    require([x['trial'] for x in maps]==[x['trial'] for x in starts if x['submitted']]
            and misses==list(standard_faults.misses(current,maps)), 'Historical selection drift')
    records = {x['trial']:x for x in current}
    original = {x['trial']:x for x in raw}
    for r in maps:
        x = records[r['trial']]
        require((x['task'],x['source'],x['reward'],original[x['trial']]['reward'])==
                (r['task'],r['source'],r['current'],r['raw']) and
                r['differences']==r['during_reset']+r['on_release']+r['later'], 'Misaligned replay')
    by_signal = {}
    choices = load('choices')
    for signal in ('pass_only','status'):
        runs = [r for r in choices if r['signal']==signal]
        require([x['config'] for x in runs]==[x['config'] for x,_,_ in BANK.catalog()],
                'Incomplete comparison')
        by_signal[signal] = dict(sessions=len(runs),invalid=sum(r['terminal'] is None for r in runs),
            correct=[sum(c) for c in zip(*(x['success_by_budget'] for x in runs),strict=True)])
    domain, history = load('universe'),load('transfer')
    return dict(cancellation=challenge(prefix),clocked=dict(configs=len(panel),starts=len(starts),submitted=len(maps),
                families=len({x['family'] for x in maps}),patterns=Counter(x['pattern'] for x in maps),
                reset_first=sum(x['first_reset'] for x in maps)),
                unsolved=dict(configs=len(misses),starts=sum(len(x['trials']) for x in misses),
                    submitted=sum(x['submitted'] for x in misses),failed=sum(x['failed'] for x in misses)),
                candidates=sum(x['checked'] for x in domain),legal=sum(x['legal'] for x in domain),
                scripted=by_signal,historical=len(history),submitted=sum(x['submitted'] for x in history),
                probes=Counter(x['stage'] for x in load('samples-vcs')))


def industry(root):
    old, = load('../rule-review/industry')
    covered = selection_industry.prior_trials()
    for tag in ('pin-faults','selection'):
        batch, = load('../'+tag+'/industry')
        covered.update(batch['added'])
    delivered = {r['trial']:r['source'] for r in consume.rows(root,old['root'],phase='V') if r['submitted']}
    def files(group):
        return len({delivered[t] for t in group})
    require((len(delivered),len(covered),files(covered))==
            (old['submissions'],old['trial_bound'],old['linked_files']), 'Prior scope drift')
    sampled = load('samples-vcs')
    trials = {r['control'] for r in sampled}
    require(len(trials)==len(sampled) and all(delivered[r['control']]==r['delivery'] for r in sampled),
            'Mismatched industrial observation')
    total = old['total']
    increments = {}
    for tag, rows in [('adaptive',load('../adaptive/vcs')),('probes',list(consume.authenticated(
                      BANK.receipts()[1],BANK.industrial))),('archive',sampled),('mechanism',load('beat-vcs')),
                      ('cancel',list(consume.authenticated(CANCEL.receipts()[1],CANCEL.industrial)))]:
        increments[tag] = {}
        for step, tool in [('compile','VCS'),('run','simv')]:
            require(all(r[step+'_exit']==0 and r[step+'_seconds']>0 for r in rows),'Lost industrial result')
            seconds = sum(r[step+'_seconds'] for r in rows)
            increments[tag][tool] = dict(jobs=len(rows),seconds=round(seconds,4))
            total[tool]['jobs'] += len(rows)
            total[tool]['seconds'] = round(total[tool]['seconds']+seconds,4)
    return dict(root=old['root'],submissions=len(delivered),previous=PINS['../rule-review/industry'],
                added=sorted(trials-covered),repeat=sorted(trials&covered),linked_files=files(covered|trials),
                trial_bound=len(covered|trials),increment=increments,total=total)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,help='Also rerun open controls and industrial sample inputs')
    args = parser.parse_args()
    print(freeze(args.out,[dict(measurements(args.prefix),industry=industry(args.root))]))
