"""Mine witnessed failures for deletion exercises, rejecting equivalent and unsolvable inputs."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json

from research.activity_mechanisms_v3 import analyze
from task_families.diagnostics_v1.objects import LEGAL, controls, parse, predict
from task_families.diagnostics_v1.oracle import score
from task_families.diagnostics_v3.pool import HOME, OLD, read, require, sha


def minimal_indices(rows, depth):
    # From empty, every earlier edge must grow occupancy by one. No reset,
    # idle, exchange or retirement can precede a depth+1 witness.
    for indices in combinations(range(len(rows)), depth + 1):
        *fill, last = (rows[i] for i in indices)
        if all(r[0] == 1 for r in fill) and last[0] == 3 and last[2] == fill[0][1]:
            yield indices


def compare(c, rows):
    traces = [predict(c,rows,k) for k in LEGAL+controls(c)]
    return score(c,'shortest_exchange',rows,traces)['reward']


def structure(rows):
    # Ignore unused pins and alpha-rename every meaningful ID in event order.
    ids = {}
    def index(x):
        return ids.setdefault(x, len(ids))
    return tuple((op, index(push) if op in (1,3) else None, index(pop) if op in (2,3) else None)
                 for op,push,pop in rows)


def mine():
    obj, = [c for c in read(OLD/'objects.json') if c['task_id']=='fifo_checker_d3_v1']
    baseline = read(HOME/'reduction.json')['origin']['initial']
    episodes = {t['trial']:t for t in analyze()}
    generated, conditions = {}, {}
    for phase in ('C','D'):
        for row in read(HOME/phase/'results.json')['rows']:
            name = row['trial_id']
            require(row['base_task_id']==obj['task_id'] and row['goal']=='shortest_exchange','Wrong task')
            record = episodes[name]
            key = '/'.join([phase,row['start_condition'],row['arm']])
            counts = conditions.setdefault(key, Counter())
            counts.update(starts=1, repeated=record['repeated_tests'], passed=int(row['outcome']['reward']==1),
                          untested=int('untested_submission' in row['uses']), tokens=row['resources']['tokens'])
            previous = None
            for test in record['public_tests']:
                counts['tests'] += 1
                if not test['received']:
                    counts['not_received'] += 1
                    previous = None
                    continue
                info = test.get('offline')
                if not info:
                    counts['invalid'] += 1
                    previous = None
                    continue
                usable = info['legal'] and info['exposed']
                if previous and previous != test['source']:
                    counts['changed_after_long'] += 1
                    counts['lost_legal_witness'] += int(not usable)
                    counts['reduced_to_minimum'] += int(usable and info['minimal_length'])
                previous = None
                if not usable or info['minimal_length']:
                    continue
                require(test['category']=='insufficient_detection','Inconsistent failure')
                previous = test['source']
                counts['long_witness'] += 1
                if previous in generated:
                    generated[previous]['seen'] += 1
                    continue
                file = HOME/phase/'exchange'/name/'artifacts'/(previous+'.txt')
                require(sha(file)==previous,'Different origin')
                rows = parse(obj,file.read_bytes())
                depth = obj['depth']
                require(len(rows)>depth+1,'Not overlong')
                wanted = list(minimal_indices(rows,depth))
                actual = [ix for ix in combinations(range(len(rows)),depth+1)
                          if compare(obj, [rows[i] for i in ix])]
                require(wanted==actual, 'Independent minimum differs')
                generated[previous] = dict(trial=name, action=test['action'], start=previous, seen=1,
                    length=len(rows), inherited=previous==baseline, solutions=len(actual),
                    shapes=len({structure([rows[i] for i in ix]) for ix in actual}),
                    input_shape=sha256(json.dumps(structure(rows)).encode()).hexdigest(),
                    first_keep=list(actual[0]) if actual else None)
    return dict(script=sha(__file__), scope='Received public failures only. Zero-based indices. Offline. '
                'No new solver actions, EDA scores or admissions. Shape ignores inactive IDs and renaming.',
                conditions=conditions, origins=list(generated.values()))


if __name__=='__main__':
    print(json.dumps(mine(),indent=2))
