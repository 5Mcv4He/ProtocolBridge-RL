"""Export numeric review tables from private frozen T0 evidence into a NEW directory."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import re

from .audit import load, file_digest
from .data import validate_input_split
from .export import read


def table(out, name, header, values):
    with (out / name).open('x', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(header.split())
        writer.writerows(values)


def diagnosis(row):
    """Additional diagnostics on saved outputs only. Never replace an original grade."""
    from task_families.sampled_service import contract, verify
    from task_families.lin_service import logic
    c = next(x for x in contract.family() if x.name == row['task'])
    try:
        errors = verify.core.errors(c, row['output'].encode())
    except logic.Invalid as exc:
        assert row['terminal']['reward'] is None
        if row['output'].startswith('```'):
            assert row['format_extracted']['reward'] == 0
            return 'fence', ''
        assert str(exc) == 'closing parenthesis'
        return 'parenthesis', ''
    assert errors and row['terminal']['reward'] == 0
    signals = [key for i, key in enumerate(c.outputs)
               if any(a[i] != b[i] for a, b in errors.values())]
    return '+'.join(signals), len(errors)


def extract(root, out, summary):
    runs = root / 'runs'
    data = root / 'data/pilot-v4'
    validate_input_split(data)
    frozen = read(data / 'frozen-before-training.json')
    assert frozen['manifest_sha256'] == file_digest(data / 'manifest.json')
    assert summary['dataset']['sha256'] == read(data / 'manifest.json')['files']
    evaluation = list(load(data / 'evaluation.jsonl'))
    results = []
    historical = {x['answer'].strip() for x in load(data / 'train.jsonl')}
    consistent = {x['answer'].strip() for x in load(data / 'consistent-targets.jsonl')}
    for entry in summary['evaluations']:
        path = runs / entry['name'] / 'evaluation/results.jsonl'
        assert file_digest(path) == entry['output_ledger_sha256']
        for i, (x, original) in enumerate(zip(load(path), evaluation, strict=True)):
            assert all(x[k] == original[k] for k in ('trial', 'task', 'stratum'))
            assert re.fullmatch(r'(stereo|lin)_[a-z0-9_]+', x['task'])
            final, held = x['terminal'], x['heldout']
            assert final['reward'] == held['reward'] and x['initial']['reward'] == 0
            diag = diagnosis(x) if i >= 24 else ('', '')
            results.append((entry['name'], 'MSCX'[i//8] + str(i%8+1), x['task'],
                            final['category'], held['category'], x['generation_tokens'],
                            x['seconds'], *diag, int(x['output'].strip() in historical),
                            int(x['output'].strip() in consistent)))
    table(out, 'cases.csv', 'run case contract terminal heldout tokens seconds diagnosis disagreements matches_history matches_consistent', results)

    losses = []
    for entry in summary['training']:
        folder = runs / entry['name'] / 'model'
        assert file_digest(folder / 'adapters.safetensors') == entry['adapter_sha256']
        assert file_digest(folder / 'initial.safetensors') == entry['initial_sha256']
        for x in load(folder / 'steps.jsonl'):
            assert x['optimizer_step'] == x['step']
            losses.append((entry['name'], x['optimizer_step'], x['loss'], x['processed_tokens'],
                           x['target_tokens'], x['seconds']))
    table(out, 'steps.csv', 'run step loss tokens answer seconds', losses)

    pressure = []
    names = [x['name'] for x in summary['matrix'] + summary['training']]
    names += [x['run'] for x in summary['inference_probes']] + ['formal15-online']
    for name in names:
        samples = list(load(runs / name / 'resources.jsonl'))
        levels = {s.get('kernel_pressure') for s in samples}
        assert len(levels) == 1
        pressure.append((name, len(samples), levels.pop(), min(s['available'] for s in samples),
                         max(s['swap_growth'] for s in samples)))
    table(out, 'pressure.csv', 'run samples kernel_level min_available_bytes max_swap_growth_bytes', pressure)

    # Release marginal lengths without sessions, text, study IDs or a link between formats.
    def pairs(size):
        return sorted((x['input'], x['output']) for x in load(root / f'data/lengths-{size}.jsonl'))
    lengths = pairs('15')
    assert lengths == pairs('05-v2') == pairs('3')
    table(out, 'lengths.csv', 'input answer', lengths)
    trace = sorted((x['total'], x['action_content']) for x in load(root / 'data/complete-traces/rows.jsonl'))
    table(out, 'traces.csv', 'total actions', trace)

    legacy = root / 'data/pilot-v2'
    old = []
    old_keys = {}
    for partition in ('train', 'valid', 'evaluation'):
        for item in load(legacy / (partition + '.jsonl')):
            if item.get('stratum') == 'memory':
                continue
            pair = (item['spec'], item['initial'])
            old.append((item.get('stratum', partition), old_keys.setdefault(pair, len(old_keys)+1)))
    table(out, 'withdrawn.csv', 'partition input', old)

    from transformers import AutoTokenizer
    from .lengths import encode
    tokenizer = AutoTokenizer.from_pretrained(root / 'models/qwen-coder-15-q4', local_files_only=True)
    train = list(load(data / 'train.jsonl'))
    normalized = list(load(data / 'consistent-targets.jsonl'))
    assert file_digest(data / 'consistent-targets.jsonl') == summary['training'][1]['data_sha256']
    ids = defaultdict(dict)

    def key(kind, item):
        return ids[kind].setdefault(item, len(ids[kind]) + 1)

    split = []
    for partition, records in [('train', train), ('valid', load(data / 'valid.jsonl')),
                               ('main', evaluation[8:])]:
        for i, x in enumerate(records):
            tokens, b = encode(tokenizer, x)
            new_id = new_size = new_label = ''
            if partition == 'train':
                y = normalized[i]
                other, n = encode(tokenizer, y)
                assert tokens[:b] == other[:n] and y['task'] == x['task']
                new_id = key('answer', y['source'])
                new_size = len(other) - n
                new_label = key('label', tuple(other[n:]))
            split.append((partition, key('input', (x['spec'], x['initial'])),
                          key('prompt', tuple(tokens[:b])), key('initial', x['initial']),
                          key('group', x['group']), key('contract', x['task']),
                          key('answer', x['source']), new_id, b, len(tokens) - b, new_size,
                          key('label', tuple(tokens[b:])), new_label))
    table(out, 'split.csv', 'partition input prompt initial group contract target consistent tokens answer short label short_label', split)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('storage', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    extract(args.storage, args.out, read(Path('experiments/phase-t0/summary.json')))
