"""Compare paired arms within size. Count the 1.5B historical rows exactly once."""
import json
from . import scale
from .qualification import files
from .review import paired_difference
from research.phase_vi.assets import require, pin


def panel(size, arm):
    merged = size != '15'
    def select(study):
        row, = [r for r in files(study) if r['run'] == study + '-' + arm]
        cfg = row['result']['plan']
        require(cfg['size'] == size and cfg['train'] == 'returnrtl-fit.json'
                and cfg['max_tokens'] == cfg['short_tokens'] == 1280, 'Budget changed')
        return row
    answers = {}
    adapter, weights = set(), set()
    if merged:
        group = select(size + 'scale')
        offset = 0
    for task, prompts in scale.parts():
        run = group if merged else select(task)
        result = run['result']
        weights.add(result['weights'])
        adapter.add(result.get('adapter', result['plan'].get('adapter')))
        if merged:
            checks = run['grade'][task]['rows']
            replies = result['rows'][offset:offset + len(checks)]
            offset += len(checks)
        else:
            checks, replies = run['grade']['rows'], result['rows']
        for t, y, g in zip(prompts, replies, checks, strict=True):
            i = t['id']
            key = task + '/' + i
            require(y['id'] == (key if merged else i) and g['id'] == i and key not in answers
                    and pin(y['text'].strip()) == g.get('response', g.get('source')), 'Mistaken match')
            answers[key] = g['category'] == 'pass'
    require(len(adapter) == len(weights) == 1 and (arm == 'base') == (None in adapter), 'Different fits')
    require(len(answers) == 100, 'Incomplete panel')
    return answers


def report():
    out = {}
    for size in ('05', '15', '3'):
        base, explicit, mixed = [panel(size, arm) for arm in ('base', '712-explicit', '712-mixed')]
        require(base.keys() == explicit.keys() == mixed.keys(), 'Unmatched panels')
        stats = out[size] = {}
        for name in ('appliedfull', 'compound', 'native', 'all'):
            keys = [k for k in base if name == 'all' or k.startswith(name + '/')]
            nodes = [dict(group='/'.join(k.split('/')[:2])) for k in keys]
            a, b, c = [[arm[k] for k in keys] for arm in (base, explicit, mixed)]
            stats[name] = dict(n=len(keys), passes=[sum(a), sum(b), sum(c)],
                               matched=paired_difference(nodes, b, c))
    return out


if __name__ == '__main__':
    print(json.dumps(report(), sort_keys=True, indent=2))
