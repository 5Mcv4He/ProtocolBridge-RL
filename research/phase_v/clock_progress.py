"""Offline scoring of intermediate revisions. No terminal details go to the solver."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze, read, require
from . import clock_wave as wave, clock_cross


def replay(bank, doc, cross, prefix):
    slot = doc['slot']
    require(slot['trial']==cross['trial'], 'Wrong session')
    history = []
    version = slot['initial']
    previous = None
    for step in doc['trace']:
        if not step['executed']:
            continue
        op, result = step['action'], step['observation']
        if op['tool']=='edit':
            code = op['content']
            h = fingerprint(code)
            require(result['source_sha256']==h, 'Different revision')
            current = clock_cross.grade(bank,slot,code,prefix)
            history.append(dict(action=step['action_index'], source=h, same=version==h, visible=[],
                                **current))
            previous, version = history[-1], h
        elif op['tool']=='test' and step['observation_delivered']:
            require(result['source_sha256']==version, 'Wrong public revision')
            if previous is not None:
                previous['visible'].append(result['status'])
    if history:
        first = cross['first']
        require(first['source']==history[0]['source'] and first['assigned']['reward']==history[0]['reward'],
                'First score mismatch')
    if cross['final']:
        require(version==cross['final']['source'] and
                (not previous or previous['reward']==cross['final']['assigned']['reward']),
                'Terminal score mismatch')
    return dict(trial=slot['trial'], edits=history, submitted=doc['audit']['submitted'],
                reward=doc['audit']['reward'], stop=doc['audit']['stop'])


def summarize(rows):
    counts = Counter()
    for row in rows:
        history = row['edits']
        valid = [r['reward']==1 for r in history]
        counts['trials'] += 1
        counts['edits'] += len(history)
        counts['repeated'] += sum(r['same'] for r in history)
        counts['edited'] += bool(history)
        counts['ever_correct'] += any(valid)
        counts['visible_pass_rejected'] += any('PASS' in r['visible'] and r['reward']==0 for r in history)
        counts['fixed_after_first'] += bool(history and not valid[0] and any(valid))
        counts['regressed'] += any(a and not b for a,b in zip(valid,valid[1:]))
        counts['recovered'] += bool(history and valid[-1] and
                                    any(a and not b for a,b in zip(valid,valid[1:])))
        counts['correct_then_wrong'] += any(valid) and not valid[-1]
        counts['ever_correct_not_submitted'] += any(valid) and not row['submitted']
        counts['correct_final_not_submitted'] += bool(history and valid[-1] and not row['submitted'])
    return counts


def run(folder, checks, name, bank, prefix, out):
    docs = read(folder/name/'records.jsonl')
    scores = read(checks/(name+'.jsonl'))
    rows = [replay(bank,d,x,prefix) for d,x in zip(docs,scores,strict=True)]
    print(name, freeze(out/(name+'.jsonl'),rows), flush=True)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for key in ('folder','checks','prefix','out'):
        cli.add_argument(key,type=Path)
    a = cli.parse_args()
    a.out.mkdir(parents=True)
    study = wave.clocked_entry.qualified(channels=True)
    for name,_ in wave.roster(study):
        run(a.folder,a.checks,name,study,a.prefix,a.out)
