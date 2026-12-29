"""Reconstruct paired controller studies and verify portable evidence."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json

from research.phase_vi.assets import pin, require
from research.phase_vi.pipeline import read, write
from ..archive import ROOT, digest, load, save, seal
from . import freeze, handoff as h, handoff_plan as p, handoff_grade as g, review

OUT = ROOT / 'handoff'
WEIGHTS = 'abd54b2555041a24c99b2b10a9e09372ae8398d3edc871d571c34fb3363c705b'


def export(root, study):
    names = [study + '-' + a for a in p.STUDIES[study][2]]
    require((root / (study + '.queue')).read_text().split() == names, 'Plan drift')
    rows = [freeze.project(root, n) for n in names]
    for r in rows:
        cfg = r['result']['plan']
        require(all(review.signature(read(root / f)) == sha for f, sha in cfg['files'].items()),
                'Input drift')
    save(OUT / (study + '.ndjson.gz'), rows)


def validate(study, arm, run, by_name, simulate=False):
    panel, mode, _ = p.STUDIES[study]
    parent = p.parent(study, arm)
    cfg = p.plan(study, arm, by_name[parent]['result']['adapter'] if parent else None)
    require(run['run'] == study+'-'+arm and run['result']['plan'] == cfg, 'Different run')
    train, test = p.material(study)
    r = review.model(run, {cfg['train']: train, cfg['test']: test},
                     'module_fit' if mode == 'full' else 'sft')
    require(r['weights'] == WEIGHTS and run.get('updates', 0) == r['steps'] and
            bool(r['steps']) == ('adapter' in r), 'Weight/training identity')
    for t, a, score in zip(h.tasks(panel), r['rows'], run['grade']['rows'], strict=True):
        require(a['id'] == t['id'] == score['id'] and score['starter'] == pin(t['draft'])
                and score['answer'] == pin(a['text']), 'Pair identity')
        text = g.unwrap(a['text'])
        src = g.revision(t, text, mode)
        require(score['fenced'] == (text != a['text'].strip()) and
                score['passed'] == (score['category'] == 'pass') and
                score['scope'] == g.scope(t, text, mode) and
                score.get('module') == (pin(src) if src else None), 'Revision mismatch')
        if 'errors' in score and score['errors'] is not None:
            require(len(score['errors']) == 2 and score['passed'] == (not any(score['errors'])),
                    'Pin verdict')
        if 'scores' in score:
            require(score['passed'] == (score['scores'] == [1, 1]), 'Historical verdict')
    if simulate:
        require(g.grade(panel, r['rows'], mode) == run['grade'], 'Different simulator verdict')
    return r


def strict(row):
    return row['passed'] and row['scope'] and not row['fenced']


def aggregate(jobs):
    rows, pairs, cells, objects = [], defaultdict(list), defaultdict(list), defaultdict(Counter)
    for run in jobs:
        for r in run['grade']['rows']:
            obj, version, mask, order = r['id'].split('/')
            cells[run['run'], obj, mask].append(strict(r))
            pairs[run['run'], obj, version, mask].append(strict(r))
            objects[obj].update(n=1, strict=strict(r), functional=r['passed'])
            rows.append(dict(r, id=run['run']+'/'+r['id']))
    summary = g.metrics(rows)
    four = [s for (_, _, mask), s in cells.items() if mask == '3' and len(s) == 4]
    summary.update(objects=objects, both_orders=sum(map(all, pairs.values())),
                   strict_discordant=sum(len(set(v)) == 2 for v in pairs.values()),
                   both_rules_and_orders_double=[sum(map(all, four)), len(four)],
                   cost=review.cost(jobs))
    return summary


def compare(left, right, damaged_only=False):
    def index(runs):
        out = {}
        for run in runs:
            seed = run['result']['plan']['seed']
            for r in run['grade']['rows']:
                if damaged_only and r['id'].split('/')[2] == '0':
                    continue
                require((seed, r['id']) not in out, 'Duplicate pair')
                out[seed, r['id']] = strict(r)
        return out
    a, b = index(left), index(right)
    require(a.keys() == b.keys(), 'Unmatched trials')
    return dict(n=len(a), **review.paired_difference(
        [dict(group=k[1].split('/')[0]) for k in a], list(a.values()), [b[k] for k in a]))


def gates():
    from . import handoff_training, handoff_frame, handoff_sources, handoff_camouflage
    return dict(historical=h.controls('historical'), blind=h.controls('blind'),
                camouflage=h.controls('camouflage'), systems=handoff_sources.controls(),
                masked=handoff_camouflage.controls(), sign=handoff_training.generate(True)[1],
                balanced=handoff_training.generate(True, balanced=True)[1],
                frame=handoff_frame.build('full', True)[1])


def replica_controls():
    from . import handoff_cross, handoff_replica
    return dict(crossing=handoff_cross.audit(True), systems=handoff_replica.controls(),
                starts=h.controls('replica'))


def collect(simulate=False):
    by_name = {}
    groups = defaultdict(list)
    for study in ('first', 'second', 'balanced', 'transfer', 'matched', 'camouflage', 'context', 'full', 'replica'):
        for arm, run in zip(p.STUDIES[study][2], load(study, OUT), strict=True):
            validate(study, arm, run, by_name, simulate)
            by_name[run['run']] = run
            groups[study+'-'+arm.split('-')[1]].append(run)
    require(len(by_name) == sum(len(v[2]) for v in p.STUDIES.values()), 'Missing study')
    return by_name, groups


def report(simulate=False):
    from .handoff_camouflage import shortcut
    by_name, groups = collect(simulate)
    controls, = load('controls', OUT)
    if simulate:
        require(controls == gates(), 'Control drift')
    contrasts = [('first-unique', 'first-shared'), ('transfer-unique', 'transfer-shared')]
    contrasts += [(k+'-sign', k+'-shape') for k in
                  ('second', 'transfer', 'balanced', 'matched', 'camouflage', 'context', 'full')]
    contrasts += [(k+'-sign', k+'-connect') for k in ('balanced', 'matched', 'camouflage')]
    contrasts += [('context-'+a, 'full-'+a) for a in ('base', 'sign', 'shape')]
    contrasts += [('matched-'+a, 'camouflage-'+a) for a in ('sign', 'shape', 'connect')]
    from . import handoff_cross, handoff_tool, handoff_wave
    contrasts += [('replica-linked', 'replica-crossed')]
    replay = ('transfer', 'matched', 'camouflage', 'context', 'full')
    decisions = list(load('decisions', OUT))
    if simulate:
        observed = [row for name, job in by_name.items() if (study := name.split('-')[0]) in replay
                    for row in handoff_tool.audit(study, job)]
        require(observed == decisions, 'Different public decisions')
    extended = list(load('decisions-long', OUT))
    if simulate:
        observed = [row for name, job in by_name.items() if (study := name.split('-')[0]) in replay
                    for row in handoff_tool.audit(study, job, True)]
        require(observed == extended, 'Different public pair decisions')
    extra, = load('replica-controls', OUT)
    if simulate:
        require(extra == replica_controls(), 'Fresh control drift')
    from . import handoff_delta
    deltas = list(load('deltas', OUT))
    if simulate:
        require(deltas == [r for n, job in by_name.items()
                if (study := n.split('-')[0]) in (*replay, 'replica')
                for r in handoff_delta.audit(study, job)], 'Event drift')
    from . import handoff_closing, handoff_bounded
    follow = handoff_closing.summarize(OUT, by_name, simulate)
    all_jobs = dict(by_name)
    for job in load('closing', OUT):
        all_jobs[job['run']] = job
    interrupted = Counter()
    continuations = {n: job['result']['resume'] for n, job in all_jobs.items() if 'resume' in job['result']}
    prior = {}
    for entry in [*load('stopped', OUT), *load('closing-stopped', OUT)]:
        trial = all_jobs[entry['run']]['result']
        prefix = entry['partial']
        require(entry['guard'] and entry['exit'] and review.signature(trial['plan']) == entry['plan'],
                'Unlinked interruption')
        name = entry['run']
        if name in continuations and continuations[name]['prior'] == entry['attempt']:
            link = continuations.pop(name)
            require(link['code'] == digest(Path(__file__).with_name('handoff_resume.py')) and
                    link['reused'] == len(prefix) and trial['rows'][:len(prefix)] == prefix,
                    'Different continuation')
            interrupted.update(continued=1, reused=len(prefix),
                               reused_tokens=sum(x['tokens'] for x in prefix))
        old = prior.get(name, [])
        require(not old or prefix[:len(old)] == old, 'Changed retry prefix')
        prior[name] = prefix
        interrupted.update(jobs=1, seconds=entry['duration'], decoded=len(prefix)-len(old),
                           generated=sum(x['tokens'] for x in prefix[len(old):]),
                           reproduced=int(trial['rows'][:len(prefix)] == prefix))
    require(not continuations, 'Unlinked recovery')
    return dict(combined=review.cost(list(all_jobs.values())), reminders=follow,
                bounded=handoff_bounded.audit(list(load('bounded', OUT)), load('full', OUT), simulate),
                interrupted=interrupted, changes=handoff_delta.summary(deltas),
                industrial=handoff_wave.audit(by_name, list(load('pins-vcs', OUT)), simulate),
                public=handoff_tool.summarize(decisions), long=handoff_tool.summarize(extended),
                public_clocks=[len(handoff_tool.PUBLIC), len(handoff_tool.PAIRS)], crossing=extra['crossing'],
                new_controls=len(extra['systems']), heuristic=handoff_cross.shortcut(),
                cost=review.cost(list(by_name.values())), shortcut=shortcut(),
                controls={k: len(v) for k, v in controls.items()},
                runs={k: g.metrics(v['grade']['rows']) for k, v in by_name.items()},
                groups={k: aggregate(v) for k, v in groups.items()},
                contrasts={a+' to '+b: compare(groups[a], groups[b], b.startswith('camouflage-')
                           and not a.startswith('camouflage-')) for a, b in contrasts})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path)
    parser.add_argument('--series', nargs='+', choices=[*p.STUDIES, 'controls'])
    parser.add_argument('--simulate', action='store_true')
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    if args.export:
        for study in args.series or [*p.STUDIES, 'controls']:
            if study == 'controls':
                save(OUT / 'controls.ndjson.gz', [gates()])
            else:
                export(args.export, study)
    elif args.publish:
        if not (OUT/'pins.json').exists():
            seal(OUT)
        write(OUT / 'summary.json', report(True))
    else:
        result = report(args.simulate)
        require(result == read(OUT / 'summary.json'), 'Published summary differs')
        print(json.dumps(result['cost'], indent=2))
        for name, r in result['groups'].items():
            s = r['by']['all']
            print(name, 'strict', s['strict'], '/', s['n'], 'both orders', r['both_orders'], '/', r['pairs'])
