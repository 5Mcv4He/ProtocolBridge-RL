"""Offline: can a sequence be minimized while preserving its objective after every single deletion?"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from task_families.fifo_subset_v1 import sweep as fifo
from task_families.probe_reduction_v1 import exhaust as buses
from task_families.diagnostics_v1.objects import LEGAL, controls, predict
from task_families.diagnostics_v3.pool import read, require, sha


def positions(mask):
    return [i+1 for i in range(mask.bit_length()) if mask >> i & 1]


def graph(rows, valid):
    """Edges remove a single origin position. Equal-valued rows may encode the same next file."""
    n = len(rows)
    full = (1<<n)-1
    require(full in valid and all(type(m) is int and 0<m<=full for m in valid),'Incomplete parent')
    seq = {m:tuple(tuple(rows[i-1]) for i in positions(m)) for m in valid}
    minimum = min(m.bit_count() for m in valid)
    best = sorted(m for m in valid if m.bit_count()==minimum)
    edges = {m:{m^(1<<i) for i in range(n) if m>>i&1 and m^(1<<i) in valid} for m in valid}
    reachable = {full}
    for m in sorted(valid,reverse=True):
        if m in reachable:
            reachable.update(edges[m])
    possible = set(best)
    for m in sorted(valid):
        if edges[m] & possible:
            possible.add(m)
    stuck = sorted(m for m in reachable if not edges[m] and m not in possible)
    lost = [(m,m|1<<i) for m in sorted(valid) for i in range(n) if not m>>i&1 and m|1<<i not in valid]
    # Measure actual deliverables separately. One value sequence can have several alignments.
    files = set(seq.values())
    can_finish = {seq[m] for m in possible}
    children = {seq[m] for m in edges[full]}
    # Every deletion of a repeated row has a realization from every alignment.
    # Separate being stuck under one-row steps from having discarded all optima.
    preserve = {seq[m] for m in valid if any(m & target == target for target in best)}
    require(can_finish<=preserve and all((seq[m] in can_finish)==(m in possible) for m in valid),
            'Inconsistent alignments')
    return dict(original=n,passing_masks=len(valid),passing_sequences=len(files),
                minimum=minimum,optimal_masks=len(best),optimal_sequences=len({seq[m] for m in best}),
                adding_one_loses_objective=len(lost),
                example_loss=[positions(m) for m in lost[0]] if lost else None,
                sufficient_first_deletions=sorted((full^m).bit_length() for m in edges[full]),
                first_distinct_files=len(children),first_stranded_files=len(children-can_finish),
                optimal_path_from_original=full in possible,
                reachable_masks=len(reachable),reachable_nonoptimal_dead_ends=len(stuck),
                distinct_reachable_nonoptimal_dead_ends=len({seq[m] for m in stuck}),
                example_dead_end=positions(stuck[0]) if stuck else None,
                can_skip_to_optimum_but_not_by_sufficient_steps=len(preserve-can_finish),
                missing_all_original_optima=len(files-preserve),
                sufficient_files_without_monotone_path=len(files-can_finish),
                minimum_masks=[positions(m) for m in best],
                outcomes=sha256(bytes(int(m in valid) for m in range(1,full+1))).hexdigest())


def masks(contract,rows,goals):
    hits = {g:set() for g in goals}
    devices = LEGAL+controls(contract)
    for mask,seq in buses.subsequences(rows):
        traces = [predict(contract,seq,k) for k in devices]
        require(traces[0]==traces[1],'Legal controls diverged')
        if all(t!=traces[0] for t in traces[2:]):
            if 'detect' in hits:
                hits['detect'].add(mask)
            if len(set(traces))==len(devices)-1:
                hits['isolate'].add(mask)
    return hits


def report(private=None):
    items = {}
    ledger = read(buses.REPORT)
    plan = read(buses.PLAN)
    require(plan==buses.design() and ledger['plan']==sha(buses.PLAN) and
            ledger['jobs'].keys()==plan['jobs'].keys(),'Unbound bus corpus')
    for eid,r in ledger['jobs'].items():
        z,_,_,_,src,rows = buses.parent(eid)
        if private:
            cfg = read(private/'activity-v1/D/act-d-00.json')['config']
            require(r==buses.run(eid,cfg,private/'activity-v3/subsets'/eid),'Mismatched bus archive')
        item = graph(rows,masks(z['contract'],rows,['isolate'])['isolate'])
        require(item['outcomes']==r['results_sha256'] and sha(src)==r['source'] and
                item['adding_one_loses_objective']==r['add_one_losses'] and
                r['compile_exit']==r['simulation_exit']==0,'Wrong bus mask set')
        items[eid] = dict(archive=r['archive'],source=sha(src),isolate=item)
    z,_,_,src,rows = fifo.parent('detect')
    proof = read(fifo.PROOF)
    require(fifo.design()==read(fifo.PLAN) and proof['plan']==sha(fifo.PLAN) and
            proof['source']==sha(src) and proof['observed']==3145728 and
            proof['compile_exit']==proof['simulation_exit']==0,'Unbound mask sweep')
    if private:
        cfg = read(private/'activity-v3/D/av3-d-07.json')['config']
        require(proof==fifo.execute(cfg,private/'activity-v4/masks'),'Mismatched FIFO archive')
    record = dict(archive=proof['archive'],source=sha(src))
    items[fifo.EID] = record
    results = masks(z['contract'],rows,fifo.GOALS)
    for g,hits in results.items():
        require(Counter(str(m.bit_count()) for m in hits)==proof['actual']['counts'][g],'Different minima')
        record[g] = graph(rows,hits)
    require(results['isolate']<=results['detect'],'Separating all must detect all')
    record['optima_containing_detect_optimum'] = sum(
        any(set(d)<=set(s) for d in record['detect']['minimum_masks'])
        for s in record['isolate']['minimum_masks'])
    return dict(reviewer=sha(__file__),fifo=sha(fifo.PROOF),buses=sha(buses.REPORT),objects=items,
                scope='Offline, nonempty ordered row deletions from each original. A passing mask retains '
                      'the engineering objective before length scoring. No held-out use or solver choices.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives',type=Path)
    print(json.dumps(report(parser.parse_args().archives),indent=2))
