"""Paired uncertainty from unavailable verdicts. Never impute outcomes in a trace."""
import argparse
from collections import defaultdict
from fractions import Fraction
from statistics import mean

from research import cross_model_checkpoint as ck
from research.cross_model_sweeps import distribution
from research.cross_model_v1.transport import require


def bounds(matrix, records):
    """Compare two services only on complete waves. Weight base objects equally."""
    waves = distribution(matrix, records)['by_sweep']
    require(waves and all(v['planned_pairs'] == v['both_started'] for v in waves.values()),
            'Incomplete wave')
    by_condition = defaultdict(dict)
    by_base = defaultdict(list)
    families = defaultdict(list)
    for s in matrix:
        key = s['condition']
        by_condition[key][s['repeat'], s['provider']] = s
    for key, slots in sorted(by_condition.items()):
        require(len(slots) == 2*len(waves) and
                len({(s['base'], s['task'], s['family']) for s in slots.values()}) == 1,
                'Different condition support across waves')
        first = next(iter(slots.values()))
        # One interval per pair, with unknowns allowed to range independently.
        pairs = []
        for wave in waves:
            left, right = (records[slots[int(wave), k]['trial']]['reward']
                           for k in ('deepseek', 'qwen'))
            lo = int(left or 0) - int(1 if right is None else right)
            hi = int(1 if left is None else left) - int(right or 0)
            pairs.append((lo, hi))
        by_base[first['base']].extend(pairs)
        families[first['family']].append((first['base'], pairs))

    def summary(groups):
        intervals = []
        observed = []
        binary = total = 0
        for pairs in groups.values():
            intervals.append(tuple(mean(Fraction(i) for i in column) for column in zip(*pairs)))
            known = [Fraction(lo) for lo, hi in pairs if lo == hi]
            if known:
                observed.append(mean(known))
            binary += len(known)
            total += len(pairs)
        return dict(bases=len(groups), pairs=total, binary_pairs=binary,
                    bases_with_binary=len(observed),
                    observed_difference=float(mean(observed)) if observed else None,
                    possible_difference=[float(mean(column)) for column in zip(*intervals)])

    def grouped(values):
        groups = defaultdict(list)
        for base, pairs in values:
            groups[base].extend(pairs)
        return summary(groups)

    return dict(contrast='deepseek_minus_qwen', waves=sorted(map(int, waves)),
                all_bases=summary(by_base),
                families={k: grouped(v) for k, v in sorted(families.items())})


def report(folder, n):
    data = ck.verify(folder, n)
    entries, matrix = ck.campaign.inventory(ck.HOME/'registry')
    slots = [dict(s, base=entries[s['condition']]['base'], family=entries[s['condition']]['family'])
             for s in matrix[:n]]
    require({s['trial'] for s in slots} == set(data['results']) and
            all({s['condition'] for s in slots if s['repeat'] == wave} == {r['condition'] for r in matrix}
                for wave in {s['repeat'] for s in slots}), 'Partial experiment support')
    return dict(inventory=ck.sha(folder/f'inventory-{n:04d}.json'), **bounds(slots, data['results']))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('n', type=int)
    cli.add_argument('--write', action='store_true')
    args = cli.parse_args()
    root = ck.HOME/'paired-study'
    path = root/f'sensitivity-{args.n:04d}.json'
    study = report(root, args.n)
    if args.write:
        ck.dump(path, study)
    require(ck.read(path) == study, 'Changed comparison')
    print(study['all_bases'])
