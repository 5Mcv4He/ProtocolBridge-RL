"""Counterfactual delivery diagnostics, never an upgrade to the original reward."""
from collections import Counter
from functools import lru_cache
import json
import re
from . import two_fields as tf, history_events as history, literals
from .qualification import files
from research.phase_vi.assets import require, pin


def limit_edits(starter, response):
    """Recover assignments using only visible damaged gates. No reference lookup."""
    targets = re.findall(r'^assign (\w+) = (\w+) == \d+;$', starter, re.M)
    if len(targets) != 2:
        return None
    for name, index in targets:
        pattern = r'\bassign\s+' + name + r'\s*=[^;]+;'
        matches = re.findall(pattern, tf.whole.ports.strip_comments(response))
        if len(matches) != 1 or not literals.accept(matches[0], index, name):
            return None
        starter, n = re.subn(pattern, lambda _: matches[0], starter)
        if n != 1:
            return None
    return starter


def close_block(response):
    """Try one deterministic action on the controlled module layout."""
    text = tf.whole.ports.strip_comments(response)
    if len(re.findall(r'\bbegin\b', text)) - len(re.findall(r'\bend\b', text)) != 1:
        return response
    if text.count('\nassign y = ') != 1:
        return response
    return text.replace('\nassign y = ', '\nend\nassign y = ')


@lru_cache(None)
def measure(obj, v, text):
    if not text or not tf.whole.permitted(text):
        return 'invalid'
    try:
        actual = tf.pins.simulate(tf.whole.ports.strip_comments(text), list(history.events()))[0]
    except ValueError as exc:
        if str(exc).startswith('Trusted core failed to compile'):
            return 'compile'
        if str(exc).startswith('Incomplete or unknown'):
            return 'unknown'
        raise
    good = actual == list(history.expected(obj, v, history.events()))
    return 'pass' if good and tf.check(obj, v, text)['category'] == 'pass' else 'mismatch'


def rows():
    for series in ('different', 'revised'):
        for run in files(series):
            for t, y, g in zip(tf.data()['test'], run['result']['rows'], run['grade']['rows'], strict=True):
                obj, v, role = t['id'].split('/')
                text = y['text'].strip()
                require(t['id'] == g['id'] == y['id'] and pin(text) == g['source'], 'Wrong output')
                starter = t['prompt'].split('endmodule\n')[0] + 'endmodule'
                require(pin(starter) == t['starter'], 'Starter drift')
                limited = limit_edits(starter, text)
                closed = close_block(text)
                def check(x):
                    return measure(obj, int(v), x)
                raw = check(text)
                require((raw == 'pass') == (g['category'] == 'pass'), 'Stress disagreement')
                yield dict(run=run['run'], id=y['id'], source=g['source'], study=series, object=obj,
                           mode=role, raw=raw, insert=closed != text, closed=check(closed),
                           extract=bool(limited), limited=check(limited))


def report():
    out = {}
    for r in rows():
        b = out.setdefault(r['study'] + '/' + r['object'], Counter())
        b.update(n=1, passed=r['raw'] == 'pass', compile=r['raw'] == 'compile',
                 unknown=r['raw'] == 'unknown', insert=r['insert'], closed=r['closed'] == 'pass',
                 still_compile=r['closed'] == 'compile', extracted=r['extract'],
                 restricted=r['limited'] == 'pass', lost=r['raw'] == 'pass' and r['limited'] != 'pass',
                 syntax_recovered=r['raw'] == 'compile' and r['closed'] == 'pass',
                 splice_recovered=r['raw'] == 'compile' and r['limited'] == 'pass')
    return out


if __name__ == '__main__':
    print(json.dumps(report(), sort_keys=True))
