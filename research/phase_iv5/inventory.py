"""Reconcile frozen exchange metadata and three pinned portable products."""
from collections import Counter
import json
from pathlib import Path

from research.cross_model_v1 import registry
from research.phase_ii import screen
from research.phase_iii import lineage, reader as legacy, suite as earlier
from research.phase_iv import budget, coverage, delivery, reader, sources, suite, supplement
from research.phase_iv.audio_suite import v, require, fingerprint

BASE = Path('experiments/cross-model-v1')
PAIRS = BASE/'paired-study'
HISTORY = BASE/'registry'
ROLES = {
    'queue': ('FIFO', 'occupancy and simultaneous exchange'),
    'sampled_receiver': ('sampled receiver', 'decision logic and masking'),
    'lin_service': ('LIN service', 'sequence and service state'),
    'sampled_service': ('sampled service', 'state retention and ordering'),
    'bus_controller': ('bus controller', 'transaction association'),
    'router_ownership': ('AXI-Lite/APB', 'independent acceptance and ownership'),
}
TEAM = {'scan':'scan_shadow', 'display':'display_boundary', 'memory':'burst_audit',
        'flash':'page_acyclic'}


def history(manifest=None):
    records = list(map(json.loads, (HISTORY/'history.jsonl').read_text().splitlines()))
    index = v.read(HISTORY/'index.json')
    extra = index['research_only']
    if manifest:
        require((records, extra) == registry.prior(manifest), 'Historical exchange mismatch')
    require(len(records) == len({r['episode'] for r in records}) == 399, 'Duplicate episode')
    for r in records:
        info = index['bases'].get(r['task'], {})
        yield dict(phase='exchange', trial=r['episode'], task=r['task'], cohort=r['protocol'],
                   family=info.get('family'), activity=info.get('form'), reviewed=r['trajectory'],
                   model=r['model'], limits={k:r[k] for k in ('actions','tests','requests')},
                   spec=r['spec'], initial=r['initial'], reward=r['reward'], category=r['category'],
                   evidence=[r['manifest'],r['line']], status='historical')
    for note in extra:
        record = note['record']
        if isinstance(record, dict) and 'file' in record:
            require(v.sha(Path(record['file'])) == record['sha256'], 'Changed exception')
        yield dict(phase='exception', trial=v.api.digest(note), cohort=note['reason'],
                   reviewed=False, evidence=record, status='research_only')
    folders = [BASE] + [PAIRS/k for k in ('derived','validation','continuation','recovery','checker-retest')]
    paths = [p for f in folders for p in sorted((f/'training').glob('*.json'))]
    paths.append(PAIRS/'training/qwen-compatibility-swd.json')
    paths.extend(sorted((PAIRS/'derived/interruptions').glob('*.json')))
    require(len(paths) == 48, 'Changed ancillary study')
    for path in paths:
        d = v.read(path)
        z = d.get('audit', d)
        if 'task' not in d:
            require(d['trial']=='qwen-ready_withdrawn' and d['schema']=='pre-send-budget-stop-v1',
                    'Unknown interrupted study')
        phase = ('compatibility' if path.parent.parent in (BASE,PAIRS) else
                 'retest' if 'checker-retest' in path.parts else 'derived')
        yield dict(phase=phase, trial=d['trial'], provider=d['provider'], reviewed='audit' in d,
                   task=d.get('task',{}).get('task_id','read_phase_ready_withdrawn'), model=d.get('requested'),
                   cohort=path.parent.parent.name, feedback=d.get('feedback'), limits=d.get('limits'),
                   tokens=z.get('reported_tokens'), requests=len(d['requests']),
                   submitted=z['submitted'], category=z['category'], reward=z['reward'],
                   source=z.get('source'), evidence=[str(path), v.sha(path)], status='historical')


def extension(bundle):
    for item, row, d in supplement.records(bundle, budget.ROOT/'coverage.jsonl'):
        yield dict(row, parent=d['slot'].get('parent_trial')), d
    d = v.read(budget.ROOT/'coverage-finish.json')
    profile = next(k for k in suite.CURRENT if d['slot']['trial'].removeprefix(
        'finish-iv-extra-') in suite.index(k))
    row = budget.entry(profile,d)
    yield dict(row, config=delivery.configuration(d['slot'],row['file']),
               parent=d['slot'].get('parent_trial')), d


def profile(task, r, phase, slot):
    family = r.get('family', task['family'])
    role, ability = ROLES.get(family, (task.get('interface'),task.get('primary')))
    current = phase in ('IV','IV-extra') and r['cohort'] in suite.CURRENT
    if phase in ('IV','IV-extra') and r['cohort'] != 'router-design':
        role, ability, _ = suite.CAPABILITIES[suite.family(r['cohort'])]
    paused = phase in ('primary','II') and screen.paused(task)
    status = ('paused' if paused else 'current' if current else 'archived'
              if phase.startswith('IV') else 'open-study' if phase == 'III' and r['cohort'] in earlier.PROFILES else 'historical')
    return dict(domain=task.get('domain') or role or family, role=role, capability=ability,
                family=family, base=task.get('base',task['task']), activity=task['activity'],
                complexity=task.get('complexity'), status=status, condition=task['condition'],
                runtime=task.get('runtime', r.get('executor','direct')),
                spec=task['spec'], initial=task.get('initial',task.get('start')),
                verifier=slot.get('verifier') or task.get('verifier') or task.get('gate'),
                origin=r.get('origin',task.get('start')), file=task['file'])


def normalize(t, r, phase, visible, slot, stop):
    fields = ('trial','task','provider','model','cohort','feedback','limits','arm','reward',
              'category','submitted','source','tokens','reviewed','candidate','repair','exclude',
              'grade_seconds','seconds','cache','output','usage','identical_edits','repeated_checks',
              'pass_then_fail','restorations','checked_after_change')
    row = {k:r.get(k) for k in fields}
    row.update(profile(t,r,phase,slot))
    row['task'] = t['task']
    require(row['initial'] == fingerprint(visible[t['file']]) and
            row['spec'] == fingerprint(visible['spec.md']), 'Unbound start')
    checks = [e['observation']['status'] for e in r['trace']
              if e['executed'] and e['action']['tool']=='test']
    config = t['condition'] if phase == 'primary' else r.get('config') or v.api.digest([r.get('base_condition',t['condition']),
              row['feedback'],row['limits'],row['runtime']])
    n = r['requests']
    return dict(row, phase=phase, config=config, tests=len(checks), first=next(iter(checks), None),
                actions=len(r['trace']), stop=stop, requests=len(n) if isinstance(n,list) else n,
                untested=r.get('untested',r.get('submitted_untested')),
                edits=sum(e['executed'] and e['action']['tool']=='edit' for e in r['trace']))


def collect(base, study, released, manifest=None, extra=()):
    rows = list(history(manifest))
    samples = []
    for t,r in lineage.consumer.load(base,lineage.PRIOR):
        samples.append((t,r,'prior',t['visible'],set()))
        phase = 'primary' if r['cohort']=='primary' else 'II'
        rows.append(normalize(t,r,phase,t['visible'],{},None))
    for r,d in legacy.load(study,sources.PIN):
        full = dict(r,trace=d['trace'],submission=d.get('submission'))
        samples.append((r,full,'current',d['initial'],set(lineage.references(d['slot']))))
        rows.append(normalize(r,full,'III',d['initial'],d['slot'],d.get('stop',{}).get('reason',d['schema'])))
    for phase, observations in [('IV',reader.load(released,coverage.PIN)),
                                ('IV-extra',extension(released))]:
        for r,d in observations:
            item = next(delivery.joined([(dict(r,keep_together=r['family']),d)]))
            samples.append(item)
            t,full,_,visible,_ = item
            rows.append(normalize(t,full,phase,visible,d['slot'],d.get('stop',{}).get('reason',d['schema'])))
    # Enrich old package metadata only when a family has a single observed mapping.
    dictionary = {}
    for row in rows:
        if row['phase']=='primary':
            dictionary.setdefault(row['family'],set()).add((row['domain'],row['role'],row['capability']))
    for row in rows:
        if row['phase']=='exchange':
            known = dictionary.get(row['family'],set())
            if len(known)==1:
                row['domain'],row['role'],row['capability'] = next(iter(known))
                row['mapping'] = 'family_inferred'
    require(len(rows)==5008 and sum(r['reviewed'] for r in rows)==4930,'Changed history')
    for observation, evidence in extra:
        rows.append(observation)
        samples.append(evidence)
    totals, groups = lineage.reconcile(samples)
    require(len({r['trial'] for r in rows}) == len(rows), 'Repeated identifier')
    for r in rows:
        r['joint'] = groups.get(r['trial'],{}).get('joint')
        r['inherited'] = groups.get(r['trial'],{}).get('inherited')
    configs = {r['config'] for r in rows if r['status']=='current'}
    require(configs==set(suite.catalog(suite.CURRENT)), 'Incomplete suite')
    return rows, totals
