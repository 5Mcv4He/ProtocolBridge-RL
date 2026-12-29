"""Rebuild the submitted module before measuring protected edits and regressions."""
from collections import Counter
import re
from pathlib import Path
import sys

from . import handoff as h
from research.phase_vi.assets import pin, require
from research.phase_vi.pipeline import read, write


def unwrap(text):
    match = re.fullmatch(r'```(?:systemverilog|verilog|sv)?[ \t]*\r?\n(.*?)\r?\n[ \t]*```',
                         text.strip(), re.S | re.I)
    return match[1].strip() if match else text.strip()


def revision(t, answer, mode):
    if mode == 'full':
        return answer.strip()
    return h.edit(t['draft'], t['names'], answer)


def scope(t, answer, mode):
    """Surface contract only. Preserve separate functional and delivery scores."""
    names = t['names']
    if mode != 'full':
        return (h.edit(t['draft'], names, answer) is not None and
                re.findall(r'\bassign\s+(\w+)\s*=', answer) == names)
    def mask(text):
        for name in names:
            # A comma-separated second assignment would change an unrelated net.
            pattern = r'\bassign\s+' + re.escape(name) + r'\s*=([^;]+);'
            rhs = re.findall(pattern, text)
            if len(rhs) != 1 or re.search(r'(?<![=<>!])=(?!=)', rhs[0]):
                return None
            text, count = re.subn(r'\bassign\s+' + re.escape(name) + r'\s*=[^;]+;',
                                  'assign ' + name + ' = ?;', text)
            if count != 1:
                return None
        return re.findall(r'\w+|\S', text)
    return mask(answer) == mask(t['draft'])


def assess(panel, t, text, mode):
    """Never feed trial substitutions back to the model or the editor."""
    clean = unwrap(text)
    candidate = revision(t, clean, mode)
    row = dict(id=t['id'], answer=pin(text), starter=pin(t['draft']), fenced=text.strip() != clean,
               category='format', passed=False, scope=scope(t, clean, mode))
    if not candidate:
        return row
    obj, v = t['obj'], t['version']
    def check(src):
        return h.verify(panel, obj, v, src)
    result = check(candidate)
    row.update(module=pin(candidate), unchanged=candidate == t['draft'],
               passed=result['category'] == 'pass', **result)
    if mode != 'full':
        correct, = [r['good'] for r in h.objects(panel) if r['obj'] == obj and r['version'] == v]
        gates = h.lines(candidate, t['names'])
        row['local'] = [check(h.merge(correct, [name], [line]))['category'] == 'pass'
                        for name, line in zip(t['names'], gates, strict=True)]
    return row


def grade(panel, answers, mode):
    output = []
    for t, y in zip(h.tasks(panel), answers, strict=True):
        require(t['id'] == y['id'], 'Answer order changed')
        output.append(assess(panel, t, y['text'], mode))
    return dict(rows=output)


def metrics(rows):
    """Use one pair for each object, version and damage mask."""
    pairs = {}
    by = {k: Counter() for k in ('all', 'clean', 'single', 'double', 'aligned', 'reverse')}
    for r in rows:
        key, reverse = r['id'].rsplit('/', 1)
        mask = int(key.split('/')[-1])
        pair = pairs.setdefault(key, {})
        require(reverse not in pair, 'Duplicated answer')
        ok = pair[reverse] = r['passed']
        for label in ('all', ('clean', 'single', 'single', 'double')[mask],
                      'aligned' if reverse == '0' else 'reverse'):
            b = by[label]
            b.update(n=1, passed=ok, strict=ok and r['scope'] and not r['fenced'], materialized='module' in r,
                     measurable=r['category'] not in ('format', 'invalid', 'compile'),
                     unchanged=r.get('unchanged', False), fenced=r['fenced'])
            b.update(damaged_total=mask.bit_count(), healthy_total=2-mask.bit_count())
            if 'local' in r:
                for j, bit in enumerate(r['local']):
                    damaged = bool(mask & (1 << j))
                    b.update(fixed=damaged and bit, damaged=damaged, preserved=not damaged and bit,
                             healthy=not damaged)
    require(all(set(v) == {'0', '1'} for v in pairs.values()), 'Unpaired')
    return dict(by=by, pairs=len(pairs), robust=sum(all(v.values()) for v in pairs.values()),
                inconsistent=sum(v['0'] != v['1'] for v in pairs.values()),
                categories=Counter(r['category'] for r in rows))


if __name__ == '__main__':
    root, study, panel, mode = sys.argv[1:]
    root = Path(root)
    for name in (root / (study + '.queue')).read_text().split():
        path = root / name
        if not (path / 'guard.json').exists():
            continue
        require(read(path / 'guard.json')['exit_code'] == 0, 'Failed job')
        data = grade(panel, read(path / 'result.json')['rows'], mode)
        if (path / 'grade.json').exists():
            require(read(path / 'grade.json') == data, 'Regrade drift')
        else:
            write(path / 'grade.json', data)
        stat = metrics(data['rows'])
        by = stat['by']
        print(name, by['all']['measurable'], by['all']['strict'], stat['robust'],
              *(v['passed'] for v in by.values()), flush=True)
