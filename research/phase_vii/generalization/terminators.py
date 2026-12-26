"""Check whether a generated-file symptom is also common in the earlier archive."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
from . import feedback
from .qualification import files
from research.phase_vi.assets import pin, require
from research.phase_vi.screen import eligible, strip_comments, lint
from .holdout import REPORT
from ..archive import save


def imbalance(text):
    if eligible(text) != 'module':
        return None
    code = strip_comments(text)
    return len(re.findall(r'\bbegin\b', code)) - len(re.findall(r'\bend\b', code))


def build(root):
    previous, = files('screen')
    all_keys, rows = [], []
    observed = Counter()
    with feedback.database(root, 'inventory.db') as db:
        for key, submitted, edited, positive in db.execute(feedback.QUERY):
            all_keys.append(key)
            text, = db.execute('select content from blob where sha=?', (key,)).fetchone()
            require(pin(text) == key, 'Changed RTL')
            delta = imbalance(text)
            if delta is None:
                observed['excluded/' + eligible(text)] += 1
                continue
            observed['module'] += 1
            observed['submission'] += submitted
            observed['edit'] += edited
            if not delta:
                continue
            tags = db.execute('select distinct kind, family from revision join session using(id) '
                              'where sha=? order by 1,2', (key,)).fetchall()
            outcome = lint(text)
            rows.append(dict(sha=key, delta=delta, submitted=submitted, edited=edited, tags=tags,
                             tools={k: r['status'] for k, r in outcome.items()}))
    require(pin(str(all_keys)) == previous['panel'], 'Different archive')
    return dict(panel=previous['panel'], counts=observed, flags=rows)


def audit():
    data, = files('terminators')
    previous, = files('screen')
    flags = data['flags']
    counts = data['counts']
    require(data['panel'] == previous['panel'] and counts['module'] == previous['stats']['module']
            and counts['module'] + sum(n for k, n in counts.items() if k.startswith('excluded/'))
            == previous['stats']['files'], 'Inconsistent panel')
    require(len(flags) == len({r['sha'] for r in flags}) and all(r['delta'] for r in flags),
            'Duplicate or unflagged')
    return dict(counts=counts, delta=Counter(r['delta'] for r in flags),
                submitted=sum(r['submitted'] for r in flags), edited=sum(r['edited'] for r in flags),
                both_rejected=sum(r['tools'] == {'iv': 'rejected', 'vl': 'rejected'} for r in flags))


if __name__ == '__main__':
    if len(sys.argv) == 2:
        save(REPORT / 'terminators.ndjson.gz', [build(Path(sys.argv[1]))])
    else:
        print(json.dumps(audit(), indent=2))
