"""Matched code-only interventions after observing dropped block terminators."""
from collections import Counter
from pathlib import Path
import re
import sys
from . import two_fields as tf, field_debug as debug, reorder, coupled
from research.phase_vi.assets import require, pin
from research.phase_vi.pipeline import read, write

LAYOUTS = ('flat', 'early', 'both')


def layout(src, change):
    require(change in LAYOUTS, 'Unknown intervention')
    head, block = src.split('always @(posedge clk) begin\n')
    body, tail = block.split('\nend\nassign y = ')
    output = 'assign y = ' + tail.removesuffix('\nendmodule')
    process = ('always @(posedge clk)\n' + body if change != 'early'
               else 'always @(posedge clk) begin\n' + body + '\nend')
    pieces = [process, output] if change == 'flat' else [output, process]
    return head + '\n'.join(pieces) + '\nendmodule'


def selected():
    return [row for row in tf.data()['test'] if row['id'].split('/')[-1] in ('aligned', 'direct')]


def data():
    tests = []
    for row in selected():
        draft, desc = row['prompt'].split('endmodule\n')
        for change in LAYOUTS:
            new = layout(draft + 'endmodule', change)
            tests.append(dict(id=change + '/' + row['id'], starter=pin(new), prompt=new + '\n' + desc))
    require(len({row['prompt'] for row in tests}) == 24, 'Repeated layout')
    return dict(test=tests)


def controls():
    rows = []
    for obj in tf.SYSTEMS:
        for v in range(2):
            for damage in range(4):
                old = tf.source(obj, v, damage)
                for change in LAYOUTS:
                    text = layout(old, change)
                    for k in (3846, 339):
                        wave = tf.trace(old, k)
                        require(wave is not None and tf.trace(text, k) == wave, 'Changed input behavior')
                    expected = 'mismatch' if damage else 'pass'
                    require(debug.measure(obj, v, text) == expected, 'Weak layout contrast')
                    rows.append(dict(object=obj, v=v, damage=damage, change=change, source=pin(text)))
    return rows


def inspect(key, text):
    change, obj, v, mode = key.split('/')
    result = debug.measure(obj, int(v), text)
    deficit = len(re.findall(r'\bbegin\b', text)) - len(re.findall(r'\bend\b', text))
    return dict(id=key, source=pin(text), category=result, deficit=deficit)


def grade(rows):
    results = []
    for t, y in zip(data()['test'], rows, strict=True):
        require(t['id'] == y['id'], 'Unexpected prompt')
        results.append(inspect(y['id'], y['text'].strip()))
    return dict(rows=results)


def analysis(series, runs, get, validate):
    from .review import model
    original = series == 'layout'
    train = coupled.training()[0] if original else reorder.intervention()
    prefix, prior = ('coupled', 'different') if original else ('vary', 'revised')
    before = {r['run'].replace(prior, series): r for r in get(prior + '.ndjson.gz')}
    require(len(runs) == 4 and {r['run'] for r in runs} == set(before), 'Missing contrast')
    if validate:
        require(get('layout-control.ndjson.gz')[0] == controls(), 'Changed controls')
    results = {}
    for run in runs:
        key = run['run']
        old = before[key]
        x = model(run, {prefix + '-fit.json': train, 'layout-test.json': data()}, 'module_fit')
        cfg = x['plan']
        require(x['weights'] == old['result']['weights'] and x['steps'] == 0 and
                all(cfg[k] == old['result']['plan'][k] for k in
                    ('adapter', 'start', 'size', 'seed', 'arm', 'max_tokens', 'short_tokens')),
                'Frozen model changed')
        if validate:
            require(grade(x['rows']) == run['grade'], 'Regrade differs')
        ref = {g['id']: g['category'] for g in old['grade']['rows']}
        by = results[key] = {}
        for t, y, g in zip(data()['test'], x['rows'], run['grade']['rows'], strict=True):
            require(t['id'] == y['id'] == g['id'] and pin(y['text'].strip()) == g['source'], 'Changed file')
            change, ident = t['id'].split('/', 1)
            bucket = by.setdefault(ident.split('/')[0] + '/' + change, Counter())
            passed = g['category'] == 'pass'
            was = ref[ident] == 'pass'
            bucket.update(n=1, before=was, after=passed, won=passed and not was, lost=was and not passed,
                          unresolved_before=ref[ident] == 'compile_or_unknown',
                          compile=g['category'] == 'compile', unknown=g['category'] == 'unknown',
                          invalid=g['category'] == 'invalid', short=g['deficit'] == 1,
                          length=y['stop'] == 'length')
    return results


if __name__ == '__main__':
    root = Path(sys.argv[1])
    if len(sys.argv) > 2:
        write(root / 'layout-check.json', controls())
        write(root / 'layout-test.json', data())
    else:
        doc = grade(read(root / 'result.json')['rows'])
        write(root / 'grade.json', doc)
        print(root.name, Counter(r['category'] for r in doc['rows']))
