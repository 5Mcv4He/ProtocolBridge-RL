"""Project observations onto a predeclared requirement set, retaining the missing cells."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import argparse

from research.phase_iv5.report import counts
from .coverage import ROOT, read, digest, freeze, require


# Aliases change only the view. Experiment identities and held groups are never recomputed here.
ALIASES = dict(rtl_design='implementation',stimulus_design='stimulus_generation',
               rtl_implementation='implementation',module_design='implementation',
               rtl_repair='debug',checker='checker_design',coverage_completion='coverage',
               synthesis_repair='synthesis_debug',scaffold_completion='completion',
               minimum='minimization',isolate='fault_isolation',detect='fault_detection',
               io_constraints='timing_constraints',pattern_design='pattern_generation')


def requirements():
    for name in ('needs','requirements'):
        path = Path(__file__).with_name(name+'.jsonl')
        if name=='needs':
            canonical = ''.join(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(',',':'))+'\n'
                                for r in read(path))
            require(sha256(canonical.encode()).hexdigest()==
                    json.loads((ROOT/'intake.json').read_text())['files']['needs'],'Requirement drift')
        for n,x in enumerate(read(path),1):
            for a in x['activities']:
                yield dict(x,id=f'{name}-{n:02d}-{a}',activity=a)


def summarize(group):
    metrics = counts(group)
    configs = Counter((x.get('config'),x.get('provider'),x.get('model')) for x in group
                      if x.get('config') and x.get('reviewed'))
    return dict(metrics,models=sorted({x['model'] for x in group if x.get('model')}),
                binary=metrics['success']+metrics['failed'],configurations=len({x['config'] for x in group if x.get('config')}),
                service_cells=len({(x['config'],x.get('provider'),x.get('model'))
                                   for x in group if x.get('config')}),
                at_least_three=sum(n>=3 for n in configs.values()),
                family_count=len({x['family'] for x in group if x.get('family')}),
                lineage_groups=len({x['joint'] for x in group if x.get('joint')}),
                no_lineage=sum(not x.get('joint') for x in group),
                without_config=sum(not x.get('config') for x in group),
                studies=Counter(x.get('phase') or 'unknown' for x in group),
                statuses=Counter(x.get('status') or 'unknown' for x in group))


def current_configs(rows):
    """Only use records with exact config fingerprints. Keep trial labels for additional studies."""
    from research.phase_iv5 import suite
    records = {r['trial']:r for r in rows}
    keys = {x['config'] for x in read(ROOT/'original.jsonl')}
    qualified = {r['config'] for r in rows if r['status']=='open-study' and r.get('config')}
    for track in ('standard','width','trailer','timing','trim','sweep','guide','distance',
                  'terms','faults','diagnosis'):
        for slot in suite.slots(track):
            r = records[slot['trial']]
            require(r['phase']=='IV.5' and r['config'] and
                    all(r[k]==slot[k] for k in ('task','spec','verifier','initial','limits')),
                    'Suite and history disagree')
            qualified.add(r['config'])
    qualified.update(r['config'] for r in rows if r.get('phase')=='IV.6' and
                     r.get('study_role') in ('role_comparison','standard','field_calibration','serial_observation','continuation'))
    return keys|qualified


def frame_starts():
    from . import uart
    for s,_,_,p in uart.catalog():
        yield dict(family='finite-uart-task-v1',task=p.name,origin=s['origin'],
                   activity='checker_design' if p.role=='monitor' else
                   {'design':'implementation','scaffold':'completion'}.get(s['origin'],'debug'),
                   condition=s['condition'],parent=p.parent)


def new_starts():
    from . import edges
    yield from frame_starts()
    for slot,_,_,p in edges.catalog():
        yield dict(family=p.family,task=p.name,origin=slot['origin'],
                   activity='scoreboard' if p.observer and p.family=='timestamp_capture' else
                   'checker_design' if p.observer else
                   {'design':'implementation','scaffold':'completion'}.get(slot['origin'],'debug'),
                   condition=slot['condition'],parent=p.family)


def gaps(rows,prototypes=(),active=None):
    if active is None:
        active = current_configs(rows)
    for req in requirements():
        a = ALIASES.get(req['activity'],req['activity'])
        def applies(x):
            raw = x.get('activity')
            return x.get('family') in req['families'] and ALIASES.get(raw,raw)==a
        group = [r for r in rows if applies(r)]
        pending = [r for r in prototypes if applies(r)]
        stats = summarize(group)
        # Explicitly keep separate the historical observation and the current entry.
        current = [r for r in group if r.get('config') in active and r['status'] not in ('paused','archived')
                   and r.get('study_role')!='reserved']
        counts_now = summarize(current)
        flags = []
        if not group:
            flags.append('no_matching_observation')
        if not current:
            flags.append('verify_current_entry' if group else
                         'pilot_required' if pending else 'build_or_qualify')
        elif not counts_now['binary']:
            flags.append('inspect_nulls')
        elif counts_now['at_least_three']<counts_now['service_cells']:
            flags.append('repetition_gap')
        if current and len({x.get('base') for x in current if x.get('base')})<2:
            flags.append('limited_base_coverage')
        if current and counts_now['lineage_groups']<2:
            flags.append('no_second_confirmed_group')
        if group and all(x.get('status')=='paused' for x in group):
            flags.append('challenge_first')
        if current and len({x.get('file') for x in current if x.get('file')})<2:
            flags.append('one_artifact_type_or_unknown')
        yield dict(req,history=stats,current_entry_evidence=counts_now,
                   uncalibrated_starts=len(pending),gaps=flags)


VIEWS = [('domain','activity'),('base','file'),('capability','family'),('role','base'),
         ('activity','complexity'),('capability','model'),('family','runtime'),
         ('family','activity'),('family','model','config'),('family','status'),('family','industrial_evidence'),
         ('family','role','activity'),('base','activity','origin'),('joint','family'),
         ('model','capability','category'),('runtime','feedback','limits')]


def tables(rows):
    for keys in VIEWS:
        groups = defaultdict(list)
        for r in rows:
            # Unmapped records must remain queryable. Do not manufacture a new source for each.
            key = json.dumps([r.get(k) for k in keys],sort_keys=True,ensure_ascii=False)
            groups[key].append(r)
        for key,g in sorted(groups.items()):
            yield dict(view=keys,cell=json.loads(key),**summarize(g))


def build(history,out,prototypes=()):
    base = json.loads((ROOT/'intake.json').read_text())['history']
    if digest(history)!=base:
        manifest, = read(history.parent/'manifest.jsonl')
        require(manifest['ledger']==digest(history) and manifest['history']==base,'Wrong joint release')
    rows = list(read(history))
    require(len({r['trial'] for r in rows})==len(rows) and
            sum(x['phase']!='IV.6' for x in rows)==8390,'Unbound launch')
    if digest(history)==base:
        from .unified import evidence
        rows = list(evidence(rows))
    result = list(gaps(rows,prototypes))
    out.mkdir()
    freeze(out/'matrices.jsonl',tables(rows))
    freeze(out/'requirements.jsonl',result)
    return dict(launches=len(rows),requirements=len(result),flags=Counter(f for x in result for f in x['gaps']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('history',type=Path)
    parser.add_argument('destination',type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.history,args.destination,list(new_starts()))))
