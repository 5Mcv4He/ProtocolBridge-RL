"""Recompute the published T0 statistics offline. No ML backend or data access."""
import argparse
from collections import Counter
import csv
import json
from math import isclose, isfinite
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2] / 'experiments/phase-t0'
STRATA = dict(M='memory', S='same_source_unseen', C='unseen_combination', X='independent_source')
REWARD = dict(invalid_submission=None, transition_mismatch=0, **{'pass': 1})


def table(name):
    with (ROOT / (name + '.csv')).open(newline='') as f:
        return list(csv.DictReader(f))


def lengths():
    for name, total, target in [('lengths', 'input', 'answer'), ('traces', 'total', 'actions')]:
        pairs = [(int(x[total]), int(x[target])) for x in table(name)]
        assert len(pairs) == 2338
        if name == 'lengths':
            pairs = [(x + y, y) for x, y in pairs]
        values = sorted(x for x, _ in pairs)
        def quantile(p):
            rank = p * (len(values) - 1)
            i = int(rank)
            return values[i] + (rank - i) * (values[i + 1] - values[i])
        print(name, 'median / P95 / max', quantile(.5), round(quantile(.95), 2), max(values))
        for budget in (512, 1024, 2048, 4096):
            kept = [(x, y) for x, y in pairs if x <= budget]
            fraction = sum(y for x, y in kept) / max(1, sum(x for x, y in kept))
            print(budget, len(kept), f'{fraction:.3%}')


def split():
    old = table('withdrawn')
    seen = {x['input'] for x in old if x['partition'] == 'train'}
    print('Withdrawn split, repeated inputs', Counter(x['partition'] for x in old
          if x['partition'] != 'train' and x['input'] in seen))
    rows = table('split')
    train, valid, main = [[x for x in rows if x['partition'] == k] for k in ('train', 'valid', 'main')]
    assert [len(train), len(valid), len(main), len(rows)] == [152, 8, 24, 184]
    def ids(items, key):
        return {x[key] for x in items}
    for key in ('input', 'prompt', 'target'):
        assert ids(train, key).isdisjoint(ids(valid + main, key))
        assert ids(valid, key).isdisjoint(ids(main, key))
    assert len(ids(main, 'prompt')) == 24 and len(ids(valid, 'prompt')) == 8
    assert ids(train, 'group').isdisjoint(ids(main[-8:], 'group'))
    assert ids(train, 'contract').isdisjoint(ids(main[8:], 'contract'))
    assert ids(train, 'consistent') <= ids(train, 'target')
    for x in train:
        assert any(y['contract'] == x['contract'] and y['target'] == x['consistent']
                   and y['answer'] == x['short'] for y in train)
    for k in ('initial', 'label', 'short_label'):
        match = 'initial' if k == 'initial' else 'label'
        print('Train', k, 'also seen in main', ['SCX'[i//8]+str(i%8+1) for i, x in enumerate(main)
              if x[match] in ids(train, k)])
    counts = {key: len(ids(train, key)) for key in ('input','prompt','initial','contract','target','consistent')}
    print('Train identities', counts, 'main targets', len(ids(main, 'target')))
    totals = [sum(int(x[k]) for x in train) for k in ('tokens', 'answer', 'short')]
    assert totals == [98909, 13266, 11837]
    print('Prompt / historical / consistent tokens', totals)


def training(summary):
    steps = table('steps')
    assert len(steps) == 456
    for run in summary['training']:
        rows = [x for x in steps if x['run'] == run['name']]
        assert [int(x['step']) for x in rows] == list(range(1, run['steps'] + 1))
        totals = [sum(int(x[k]) for x in rows) for k in ('tokens', 'answer')]
        assert totals[1] == 2 * run['answer_tokens_one_pass']
        assert totals[0] - totals[1] == 2 * run['input_tokens_one_pass']
        speed = totals[0] / sum(float(x['seconds']) for x in rows)
        assert isclose(speed, run['tokens_per_second'])
        loss = [float(x['loss']) for x in rows]
        assert all(isfinite(x) for x in loss)
        print(run['name'], len(rows), 'steps, first/last 10 mean loss',
              round(mean(loss[:10]), 5), round(mean(loss[-10:]), 5), 'tokens/s', round(speed, 2))
    for x in summary['inference_probes']:
        assert isclose(x['decoded_tokens'] / x['generation_wall_seconds'], x['tokens_s'])
    samples = table('pressure')
    assert len(samples) == 23 and all(int(x['max_swap_growth_bytes']) == 0 for x in samples)
    print('Kernel pressure unavailable', [x['run'] for x in samples if not x['kernel_level']])


def evaluation(summary, intervals):
    rows = table('cases')
    assert len(rows) == 160
    models = {}
    contracts = {}
    for entry in summary['evaluations']:
        name = entry['name']
        cases = [x for x in rows if x['run'] == name]
        assert [x['case'] for x in cases] == [f'{k}{i}' for k in STRATA for i in range(1, 9)]
        for x in cases:
            assert contracts.setdefault(x['case'], x['contract']) == x['contract']
            assert x['terminal'] == x['heldout']
        for code, key in list(STRATA.items()) + [('', 'primary')]:
            part = [x for x in cases if (x['case'][0] == code if code else x['case'][0] != 'M')]
            counts = Counter(REWARD[x['terminal']] for x in part)
            s = entry['groups'][key]
            assert (len(part), counts[1], counts[0]+counts[1]) == (s['n'], s['correct'], s['valid_binary'])
            assert isclose(mean(int(x['tokens']) for x in part), s['mean_output_tokens'])
            assert isclose(sum(float(x['seconds']) for x in part), s['seconds'])
        print(name, 'primary rewards', dict(counts))
        print('Passes matching own SFT text after strip', [x['case'] for x in cases[8:]
              if x['terminal'] == 'pass' and x['matches_consistent' if 'consistent' in name else 'matches_history'] == '1'])
        models[name] = [dict(trial=x['case'], task=x['contract'], stratum=STRATA[x['case'][0]],
                             terminal=dict(reward=REWARD[x['terminal']])) for x in cases]
    pairs = [('formal15-base', k, v) for k, v in summary['paired_to_base'].items()]
    pairs += [('formal15-raw-eval', 'formal15-consistent-eval', summary['data_strategy_pairwise']),
              ('formal15-raw-eval', 'formal15-online-eval', summary['online_paired_to_warm_start'])]
    for a, b, expected in pairs:
        delta = {x['trial']: int(y['terminal']['reward'] == 1) - int(x['terminal']['reward'] == 1)
                 for x, y in zip(models[a], models[b]) if x['stratum'] != 'memory'}
        wins = [k for k, v in delta.items() if v == 1]
        losses = [k for k, v in delta.items() if v == -1]
        assert (len(wins), len(losses)) == (expected['primary']['improved'], expected['primary']['regressed'])
        print(a, '->', b, 'gained', wins, 'lost', losses)
        if intervals:
            from .analyze import compare
            assert compare(models[a], models[b]) == expected
    if intervals:
        print('All paired intervals and descriptive tests match.')


def online(summary):
    groups = json.loads((ROOT / 'gradients.json').read_text())
    audit = summary['online']
    version = summary['training'][0]['adapter_sha256']
    assert version == audit['before_sha256']
    rewards = Counter()
    updates = []
    for i, row in enumerate(groups):
        assert row['group'] == i and row['before'] == version and len(row['rewards']) == 4
        rewards.update(row['rewards'])
        changed = set(row['rewards']) >= {0, 1}
        assert changed == row['updated'] == (version != row['after'])
        if changed:
            assert row['delta_l2'] > 0 and row['replayed_gradient_l2'] > 0 and row['changed_tensors'] == 32
            updates.append(i)
        version = row['after']
    assert version == audit['after_sha256'] and len(updates) == audit['updates']
    assert rewards == Counter({1: 8, 0: 17, None: 7})
    print('Online rewards', dict(rewards), 'update groups', updates)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--intervals', action='store_true', help='Also compare using NumPy and SciPy')
    args = parser.parse_args()
    summary = json.loads((ROOT / 'summary.json').read_text())
    lengths()
    split()
    training(summary)
    evaluation(summary, args.intervals)
    online(summary)
