"""Reconcile the two I/O budget failures with measured DC/PT evidence.

No alternate submission is evaluated here. Only public tests and the actual
terminal file are counted. The grading inputs for other roles stay separate.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path

from research.cross_model_checkpoint import HOME, dump, read, require, sha
from research.cross_model_v1 import exchange
from task_families.io_timing_v1 import gate, jobs, task

BASE = HOME/'paired-study'
OUT = BASE/'io-review.json'
KEY = '54be526a6d3f48094660'


def observed(row):
    result = exchange.analyze(row)
    require(row['task']['task_id'] == task.TASK and result['submitted'] and result['reward'] == 0
            and row['initial']['spec.md'] == (jobs.HERE/'spec.md').read_text(), 'Different I/O task')
    content = row['initial']['constraints.json'].encode()
    for event in row['trace']:
        if not event['executed']:
            continue
        action = event['action']
        if action['tool'] == 'edit':
            content = action['content'].encode()
        elif action['tool'] == 'test':
            name = f"public-{event['action_index']:02d}"
            yield name, content, row['public'][name]
    yield 'terminal', content, row['terminal']


def mismatches(values):
    # Solve the board boundaries independently of the scoring table.
    # For hold, the earliest arriving transition must clear receiver hold.
    checks = {}
    for port, early, late, shortest, longest in [('a',80,300,30,110), ('b',160,370,60,150)]:
        low, high = values[port]
        checks[port+'.min'] = low-shortest == early
        checks[port+'.max'] = high-longest == late
    for port, shortest, longest, hold, setup in [('y',40,120,160,200), ('z',70,190,300,240)]:
        low, high = values[port]
        checks[port+'.min'] = shortest-low == hold
        checks[port+'.max'] = high-longest == setup
    return [k for k, ok in checks.items() if not ok]


def check(raw, receipt, measure):
    source = sha256(raw).hexdigest()
    require(receipt['source_sha256'] == source == measure['source'], 'Changed constraint file')
    try:
        values = jobs.parse(raw)
    except ValueError:
        require(receipt['category']=='invalid_submission' and receipt['reward'] is None
                and measure == dict(source=source, applied=None, pt_seconds=None)
                and not receipt['verification_complete'], 'Invalid file counted as an execution')
        return None
    require(receipt['category']=='transaction_mismatch' and receipt['reward']==0
            and receipt['verification_complete'] and measure['applied']==values
            and 0 < measure['pt_seconds'] < 130 and 0 < receipt['compile_seconds'] < 130,
            'Missing or different tool evidence')
    wrong = mismatches(values)
    require(wrong, 'Independent check disagrees with failure')
    return wrong


def analyze(home=None):
    rows = {}
    stats = Counter()
    if home is None:
        existing = read(OUT)['trials']
    else:
        grader = task.bind(read(home/'bundle.json')['activities'][task.TASK])
    for provider in ('deepseek', 'qwen'):
        key = f'{provider}-{KEY}-01'
        path = BASE/'training'/(key+'.json')
        costs = BASE/'accounting'/(key+'.json')
        grades = read(costs)['grades']
        runs = {}
        for name, raw, receipt in observed(read(path)):
            h = sha256(raw).hexdigest()
            if home is None:
                measure = existing[key]['checks'][name]['measurement']
            else:
                folder = home/'primary'/key
                directory = folder/'session'/name
                role = 'terminal' if name=='terminal' else 'public'
                result = gate.replay(grader, directory, role, h)
                require(exchange.receipt(result)==receipt and sha(directory/'result.json')==grades[name]['digest'],
                        'Unbound DC/PT measurement')
                measure = dict(source=h, applied=result.get('applied_ps'), pt_seconds=result.get('pt_seconds'))
            wrong = check(raw, receipt, measure)
            runs[name] = dict(measurement=measure, wrong_fields=wrong, receipt=grades[name]['digest'])
            if wrong is None:
                stats['invalid'] += 1
            else:
                stats.update(measured=1, checks=8, pt_seconds=measure['pt_seconds'],
                             dc_seconds=receipt['compile_seconds'])
        require(set(runs)==set(grades), 'Missing test')
        rows[key] = dict(projection=sha(path), costs=sha(costs), checks=runs)
    return dict(schema='paired-io-evidence-v1', analyzer=sha(__file__), totals=stats, trials=rows)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--export-from',type=Path)
    args = cli.parse_args()
    if args.export_from:
        dump(OUT, analyze(args.export_from))
    result = analyze()
    require(read(OUT)==result, 'Changed measurement or attribution')
    print(result['totals'])
