"""Project guarded local jobs onto portable solver evidence. No checkpoints or raw logs."""
from collections import Counter, defaultdict
from pathlib import Path
import json

from research.phase_vi.assets import pin, require
from research.phase_vi.pipeline import read
from research.phase_vii.archive import ROOT, save, load, digest
from research.phase_vii.generalization import freeze, review, handoff_grade as g
from research.phase_vii.generalization.handoff_report import WEIGHTS
from . import study, verify, tasks, boundary

OUT = ROOT.parent / 'phase-viii'


def export(root, key):
    names = [key + '-' + a for a in study.ALL[key].arms]
    require((root / (key + '.queue')).read_text().split() == names, 'Plan drift')
    rows = [freeze.project(root, n) for n in names]
    for r in rows:
        cfg = r['result']['plan']
        require(all(digest(root / f) == sha for f, sha in cfg['files'].items()), 'Input drift')
    save(OUT / (key + '.ndjson.gz'), rows)


def stopped(root):
    for folder in sorted((root/'interrupted').glob('*/*')):
        name = folder.name
        guard = read(folder/'guard.json')
        file = folder/'outputs.ndjson'
        steps = folder/'steps.ndjson'
        rows = []
        if file.exists():
            for line in file.read_bytes().splitlines():
                r = json.loads(line)
                require(len(r.pop('ids')) == r['tokens'], 'Lost tokens')
                rows.append(r)
        yield dict(run=name, plan=digest(root/(name+'.json')),
                   attempt=digest(file) if file.exists() else None,
                   steps=len(steps.read_bytes().splitlines()) if steps.exists() else 0,
                   ledger=digest(steps) if steps.exists() else None,
                   duration=guard['seconds'], guard=guard['guard_stop'],
                   exit=guard['exit_code'], partial=rows)


def interruptions(by_name, entries):
    summary = Counter()
    previous = {}
    resumed = {n: job['result']['resume'] for n,job in by_name.items() if 'resume' in job['result']}
    for entry in entries:
        name = entry['run']
        trial = by_name[name]['result']
        prefix = entry['partial']
        require(entry['guard'] and entry['exit'] and review.signature(trial['plan']) == entry['plan'],
                'Unlinked interruption')
        if name in resumed and resumed[name]['prior'] == entry['attempt']:
            link = resumed.pop(name)
            require(link['code'] == digest(Path(review.__file__).with_name('handoff_resume.py'))
                    and link['reused'] == len(prefix) and trial['rows'][:len(prefix)] == prefix,
                    'Different continuation')
            summary.update(continued=1, reused=len(prefix))
        old = previous.get(name, [])
        require(not old or prefix[:len(old)] == old, 'Changed retry prefix')
        previous[name] = prefix
        summary.update(attempts=1, seconds=entry['duration'], decoded=len(prefix)-len(old),
                       generated=sum(x['tokens'] for x in prefix[len(old):]),
                       discarded_steps=0 if prefix else entry['steps'])
    require(not resumed, 'Missing interruption')
    return summary


def validate(key, arm, run, by_name, simulate=False):
    info = study.ALL[key]
    parent = study.parent(key, arm)
    cfg = study.plan(key, arm, by_name[parent]['result']['adapter'] if parent else None)
    require(run['run'] == key+'-'+arm and run['result']['plan'] == cfg, 'Different run')
    train, test = study.material(key)
    r = review.model(run, {cfg['train']: train, cfg['test']: test},
                     'module_fit' if info.mode == 'full' else 'sft')
    require(r['weights'] == WEIGHTS and run.get('updates', 0) == r['steps'] and
            bool(r['steps']) == ('adapter' in r), 'Weight/training identity')
    answers = r['rows']
    scores = run['grade']['rows']
    for q, ans, score in zip(test['test'], answers, scores, strict=True):
        require(ans['id'] == q['id'] == score['id'] and q['starter'] == score['starter'] and
                score['answer'] == pin(ans['text']), 'Question identity')
        require(score['passed'] == (score['category'] == 'pass') and
                score['fenced'] == (g.unwrap(ans['text']) != ans['text'].strip()) and
                score['strict'] == (score['scope'] and not score['fenced'] and score['passed']),
                'Wrong verdict')
    if info.panel == 'field':
        from . import field
        for t,a,score in zip(field._cases(),answers,scores,strict=True):
            text = g.unwrap(a['text'])
            src = g.revision(t,text,'context')
            lines = text.splitlines()
            scope = (g.scope(t,text,'context') and len(lines)==2 and
                     all(line.rstrip().endswith(';') for line in lines))
            require(scope == score['scope'] and score.get('candidate')==(pin(src) if src else None),
                    'Historical edit drift')
            if 'scores' in score:
                require(len(score['scores'])==2 and score['passed']==all(score['scores']),
                        'Changed terminal verdict')
            elif 'errors' in score:
                require(len(score['errors'])==2 and score['passed']==(not any(score['errors'])),
                        'Changed waveform errors')
            else:
                require(not score['passed'], 'Unsupported success')
        if simulate:
            require(field.grade(answers) == run['grade'], 'Field replay drift')
        return
    for t, a, score in zip(tasks.cases(info.panel), answers, scores, strict=True):
        text = g.unwrap(a['text'])
        src = g.revision(t, text, info.mode)
        require(score['scope'] == g.scope(t, text, info.mode) and
                score.get('candidate') == (pin(src) if src else None), 'Revision mismatch')
        if 'errors' in score:
            require(score['passed'] == (score['errors'] == 0) and
                    score['retained']+score['removed'] == score['original'] and
                    score['retained']+score['regressed'] == score['errors'], 'Event count drift')
        else:
            require(not score['passed'], 'Missing pin evidence')
    if simulate:
        require(verify.grade(info.panel, info.mode, answers) == run['grade'], 'Pin replay drift')


def collect(simulate=False):
    by_name = {}
    groups = defaultdict(list)
    require(boundary.protocol() == read(OUT/'design.json'), 'Study changed')
    for key, info in study.ALL.items():
        for arm, run in zip(info.arms, load(key, OUT), strict=True):
            validate(key, arm, run, by_name, simulate)
            name = run['run']
            require(name not in by_name, 'Duplicate job')
            by_name[name] = run
            groups[key+'-'+arm.split('-')[1]].append(run)
    return by_name, dict(groups)
