"""Audit delivered trim categories and replay the earlier public signal on the same bytes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from research.cross_model_trim_paths import qualify, ex, require, sha, read, HOME
from research.cross_model_checkpoint import dump
from task_families.probe_reduction_v1 import observed
from task_families.diagnostics_v1 import bank

BASE = HOME/'paired-study'
KEY = '215a97c3349d750437d4-01'
OUTPUT = BASE/'trim-signal.json'


def signal(grader,raw,receipt):
    require(receipt['schema']=='diagnostic-grade-v1' and receipt['grader_sha256']==sha(bank.__file__)
            and receipt['category'] in ('pass','insufficient_detection')
            and receipt['verification_complete'] is True and type(receipt['distinct_signatures']) is int,
            'Only completed public diagnostics')
    stats = observed.observe(grader,raw,receipt)
    if stats['distinct']==stats['required']:
        direction = 'satisfied' if stats['minimum_met'] else 'shorten_preserving_separation'
    else:
        direction = 'recover_separation'
    return dict(candidate=receipt['source_sha256'], direction=direction, **stats)


def analyze(path,archive=None,proof=None):
    d = read(path)
    name = d['task']['task_id']
    folder = Path('tasks')/name
    rows, wins, classes = qualify(name)
    contract = ex.parent(read(folder/'task.json')['origin'])[0]['contract']
    g = SimpleNamespace(c=contract, initial=rows, limit=min(i.bit_count() for i in wins))
    masks = {tuple(map(tuple,s)):m for m,s in ex.subsequences(rows)}
    require(d['trial']==path.stem and d['feedback']=='category' and
            d['initial']['spec.md']==(folder/'spec.md').read_text() and
            d['initial']['tests.json']==(folder/'workspace/tests.json').read_text(),
            'Changed base')
    tests = {}
    raw = d['initial']['tests.json'].encode()
    submitted = False
    for e in d['trace']:
        if not e['executed']:
            continue
        require(not submitted,'Activity after submit')
        a = e['action']
        if a['tool']=='edit':
            raw = a['content'].encode()
            require(sha256(raw).hexdigest()==e['observation']['source_sha256'],'Edit drift')
        elif a['tool']=='submit':
            submitted = True
        elif a['tool']=='test':
            key = 'public-%02d'%e['action_index']
            receipt = d['public'][key]
            if archive:
                original = read(archive/path.stem/'session'/key/'result.json')
                require(receipt.items()<=original.items(),'Different receipt')
                extra = {k:original[k] for k in ('goal','schema','grader_sha256','distinct_signatures')}
            else:
                extra = proof['tests'][key]['public_fields']
            require(set(extra)=={'goal','schema','grader_sha256','distinct_signatures'},'Invalid receipt fields')
            summary = signal(g,raw,dict(**receipt,**extra))
            obs = e['observation']
            mask = masks[tuple(map(tuple,json.loads(raw)))]
            require(obs==dict(status='FAIL',category=receipt['category'],source_sha256=summary['candidate'],
                        remaining_test_calls=3-len(tests)) and receipt['reward']==0
                    and classes[mask]==summary['distinct'] and e['observation_delivered'] is True,
                    'Unmatched delivery or trace')
            tests[key] = dict(public_fields=extra, delivered_category=receipt['category'],
                              delivered_direction=False, offline=summary)
    require(submitted and raw==d['submission'].encode() and len(tests)==4 and tests.keys()==d['public'].keys(),
            'Incomplete series')
    terminal = d['terminal']
    source = sha256(raw).hexdigest()
    final = json.loads(raw)
    mask = masks[tuple(map(tuple,final))]
    solutions = [m for m in wins if m&mask==m and m.bit_count()==g.limit]
    require(terminal['evaluation_role']=='terminal' and terminal['source_sha256']==source
            and terminal['verification_complete'] and terminal['reward']==0
            and terminal['category']=='insufficient_detection' and terminal['checked']==5*len(final)
            and mask in wins and len(final)>g.limit and solutions,'Unconfirmed overlength submission')
    return dict(projection=sha(path), tests=tests, submission=source, mask=mask, length=len(final),
                minimum=g.limit, reachable_minima=len(solutions),
                publicly_tested=any(r['offline']['candidate']==source for r in tests.values()))


def study(archive=None):
    original = read(OUTPUT) if not archive else None
    results = {}
    for provider in ('deepseek','qwen'):
        path = BASE/'training'/f'{provider}-{KEY}.json'
        results[provider] = analyze(path,archive,original['results'][provider] if original else None)
    report = dict(schema='paired-trim-signal-v1',adapter=sha(__file__),feedback=sha(observed.__file__),
                  enumeration=sha(ex.REPORT), results=results, new_requests=0)
    if original:
        require(report==original,'Replay differs')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--primary',type=Path)
    args=parser.parse_args()
    data=study(args.primary)
    if args.primary:
        dump(OUTPUT,data)
    for k,v in data['results'].items():
        print(k,v['reachable_minima'],v['publicly_tested'],[t['offline']['direction'] for t in v['tests'].values()])
