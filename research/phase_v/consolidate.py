"""Rebuild the expanded requirement evidence without changing original denominators."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from research.phase_iv5.report import counts
from research.phase_iv6 import matrix,stability
from research.phase_iv6.coverage import read,digest,require,freeze
from . import links,history
from .calibration import calibration,report,DATA,PATHS
from .services_entry import SERVICES

PANELS = [
    (PATHS,'09942f888d5424ec0dcb49ca107261442fe0b5e53287c3f12d62d4cbcb0d3d9f'),
    (SERVICES,'a7dda974e45985f6669e3890ca7643ed6bacb467b006108eebca8cf3097f5511')
]
ROLES = {
    'queue':('buffer','three-slot FIFO','occupancy and order'),
    'router_ownership':('routing','request arbiter','response identity'),
    'uart_spool':('serial','byte transmitter','pending slot replacement'),
    'bus_controller':('registers','register endpoint','wait and commit'),
}


def fresh(versions,folder):
    seen = set()
    for bank,pin in PANELS:
        rows,batches = calibration(bank,3,folder,folder/f'{bank.stem}-12.jsonl',pin,seen)
        for b in batches:
            for doc in read(folder/b['batch']/'records.jsonl'):
                t = doc['slot']['trial']
                require(t not in versions,'Repeated observation')
                versions[t] = history.edits(doc)
        for r in rows:
            domain,role,capability = ROLES[r['family']]
            r.update(domain=domain,role=role,capability=capability,
                     phase='V',status='open-study',component=bank.stem,
                     study_role='calibration',base=r['family'],cohort=r['window'],
                     industrial_evidence=['terminal controls'],industrial_jobs=[])
        yield bank.stem,rows,batches


def build(ledger,index,out,folder=DATA/'calibration'):
    old,versions = links.load(ledger,index)
    initial = list(read(DATA/'original.jsonl'))
    require(digest(DATA/'original.jsonl')=='ed42f80ed43f3d62ef1eb996216789df2d414cdcd830b7f463533564e0d49c31',
            'Changed original requirements')
    active = matrix.current_configs(old)
    added,reports = [],{}
    for name,rows,batches in fresh(versions,folder):
        reports[name] = report(rows,batches)
        added.extend(rows)
    active.update(x['config'] for x in added)
    records = old+added
    require(len(records)==len({r['trial'] for r in records}),'Duplicate trial')
    lineage = links.connect(records,versions)
    updated = list(matrix.gaps(records,list(matrix.new_starts()),active))
    changes = []
    for before,after in zip(initial,updated,strict=True):
        require(before['id']==after['id'],'Different requirement')
        changes.append(dict(after,before=before['gaps'],
                            observations_added=after['history']['records']-before['history']['records']))
    out.mkdir(parents=True)
    trial_pin = freeze(out/'additional.jsonl',added)
    scope = freeze(out/'transition.jsonl',changes)
    summary = dict(cumulative=counts(records),new=stability.rates(added),
                   repeats=stability.repeats(added),lineage=lineage,
                   before=Counter(k for r in changes for k in r['before']),
                   after=Counter(k for r in changes for k in r['gaps']),
                   additional=trial_pin,transition=scope)
    freeze(out/'details.jsonl',[reports])
    return freeze(out/'results.jsonl',[summary])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    for key in ('ledger','index','out'):
        parser.add_argument(key,type=Path)
    args = parser.parse_args()
    print(build(args.ledger,args.index,args.out))
