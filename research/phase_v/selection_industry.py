"""Count simulator jobs separately from archive submissions covered by those jobs."""
from argparse import ArgumentParser
import json
from pathlib import Path

from research.phase_iv6.coverage import freeze,require
from . import (clocked_audit,consume,contrast_results,industrial,pin_report,
               public_selection,selection_report, snapshots,stream_entry)


def prior_trials():
    monitor = consume.single(consume.authenticated(snapshots.MONITOR.directory/'industry.jsonl',
        '609e7f72daf0d3fe70eec9c8fd235d5bb9374f615f50c0a2877f6aa576e3a1be'))
    results = industrial.ROOT/'results'
    updates = consume.single(consume.authenticated(results/'industry-update.jsonl',monitor['previous']))
    original = consume.single(consume.authenticated(results/'industry.jsonl',updates['original']))
    ids = set(original['sample']['trials']+updates['response_trials']+monitor['added'])
    for row in consume.authenticated(snapshots.CONTRAST.directory/'submitted.jsonl',contrast_results.SUBMITTED):
        ids.update(row['files'])
    ids.update(clocked_audit.frozen('industry')[0]['added'])
    return ids


def matches(submitted,donors,observations):
    pairs = {}
    for row in observations:
        trials = [t for t in donors if donors[t]==row['delivery'] and t in submitted
                  and submitted[t]['task']==row['task'] and submitted[t]['source']==donors[t]]
        require(len(trials)==1,'Ambiguous or missing archive match')
        trial = trials[0]
        role = row['control']
        seen = pairs.setdefault(trial,{})
        require(role not in seen,'Repeated control')
        seen[role] = row['outcome']
    for roles in pairs.values():
        require(roles.get('public')=='pass' and len(roles)==2 and
                roles.get('withdrawal',roles.get('terminal'))=='counterexample','Incomplete review')
    return set(pairs)


def accounting(root):
    base = consume.single(consume.authenticated(selection_report.BASE.parent/'pin-faults/industry.jsonl',
        '6930266c91494ccbc5590529d5d9ffd828b5dd59829837bab63b3c53955c7801'))
    require(base==pin_report.industry(root),'Previous accounting changed')
    submitted = {r['trial']:r for r in consume.rows(root,base['root'],phase='V') if r['submitted']}
    prior = prior_trials().union(base['added'])
    def files(trials):
        return len({submitted[t]['source'] for t in trials})
    require(len(prior)==base['trial_bound'] and files(prior)==base['linked_files'],'Trial union mismatch')
    records = {}
    for bank in (stream_entry.STREAMS,stream_entry.PROBES):
        bank.audit()
        records[bank.stem] = list(consume.authenticated(bank.receipts()[1],bank.industrial))
    for name in ('bridge','industrial'):
        records[name] = selection_report.data(name)
    donors = {t:public_selection.fingerprint(src) for t,src in public_selection.archive()}
    sampled = matches(submitted,donors,records['industrial'])
    events = []
    for name,group in records.items():
        for row in group:
            for role,tool in [('compile','VCS'),('run','simv')]:
                # The reduced retrieval projection records only successful process exits.
                require((name=='industrial' or row[role+'_exit']==0) and
                        len(row[role+'_sha256'])==64 and row[role+'_seconds']>0,'Invalid receipt')
                events.append(dict(tool=tool,seconds=row[role+'_seconds']))
    extra = industrial.tally(events)
    total = dict(base['total'])
    for tool,values in extra.items():
        total[tool] = {k:round(v+total[tool][k],4) for k,v in values.items()}
    return dict(root=base['root'],total=total,increment=extra,submissions=len(submitted),
                controls={k:len(v) for k,v in records.items()},rechecked=sorted(sampled),
                added=sorted(sampled-prior),trial_bound=len(prior|sampled),linked_files=files(prior|sampled))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--save',type=Path)
    args = parser.parse_args()
    result = accounting(args.root)
    if args.save:
        print(freeze(args.save,[result]))
    print(json.dumps(result,sort_keys=True))
