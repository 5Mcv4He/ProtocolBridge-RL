"""Within-seed factorial contrasts. Cells are crossed observations, never independent sources."""
import argparse
from collections import Counter
import json
from .qualification import files
from .site_report import compare
from . import reorder
from research.phase_vi.assets import require


def factorial():
    tasks = reorder.data()['test']
    cells = {k: files(k) for k in ('reorder', 'permute', 'endpoint', 'vary')}
    effects = {}
    for factor, a, b, c, d in [('order', 'reorder', 'permute', 'endpoint', 'vary'),
                                 ('end', 'reorder', 'endpoint', 'permute', 'vary')]:
        one = compare(cells[a], cells[b], tasks)
        two = compare(cells[c], cells[d], tasks)
        effects[factor] = {}
        for tag, row in one.items():
            other = two[tag]
            effects[factor][tag] = dict(
                cells=[row['before'], row['after'], other['before'], other['after']],
                n=row['n'], simple=[row['macro'], other['macro']],
                interaction=other['macro'] - row['macro'],
                changes=[[s['won'], s['lost']] for s in (row, other)])
    for tag, row in effects['order'].items():
        require(abs(row['interaction'] - effects['end'][tag]['interaction']) < 1e-9, 'Cell mismatch')
    return effects


def placement():
    from . import layout
    from .double_review import frozen
    results = {}
    for series in ('layout', 'placement'):
        stats = layout.analysis(series, files(series), frozen, False)
        combined = {}
        for run in stats.values():
            for cell, record in run.items():
                combined.setdefault(cell, Counter()).update(record)
        for obj in layout.tf.SYSTEMS:
            levels = [combined[obj + '/' + change] for change in layout.LAYOUTS]
            require(len({(s['before'], s['unresolved_before']) for s in levels}) == 1,
                    'Different baselines')
            require(all(s['n'] == 16 and s['before'] + s['won'] == s['after'] + s['lost']
                        for s in levels), 'Mismatched cells')
        results[series] = combined
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('experiment', choices=('training', 'layout'))
    name = parser.parse_args().experiment
    print(json.dumps(factorial() if name == 'training' else placement(), indent=2))
