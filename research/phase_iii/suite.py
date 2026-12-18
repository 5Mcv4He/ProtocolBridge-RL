"""Operator-side open engineering suite. No model service or commercial tools."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import (active_inputs, cells, logic_pair, named, partial, pin_report, receiver,
               reduction, service_scope, wave_study, witness)
from .exchange import v, require

PROFILES = ('cells','pairs','encoding','logic-study','witnesses','pin-study','active-study',
            'partial-study','service0','service1','scope-study','wave-study','reduce-study','join-study','reserve-study','keep-study','component-study',
            'mask-study',
            'shrink-study','executor-study',
            'patch-study')


def allocation(profile):
    if profile in ('cells','pairs','encoding'):
        original = list(receiver.assignment())
        return {'cells':iter,'pairs':cells.pair,'encoding':named.allocation}[profile](original)
    if profile=='executor-study':
        from . import executor_study
        return executor_study.allocation()
    if profile=='mask-study':
        from . import masking
        return masking.allocation()
    if profile=='shrink-study':
        from . import shrink
        return shrink.allocation()
    if profile=='patch-study':
        from . import regressions
        return regressions.allocation()
    if profile=='component-study':
        from . import admission_component
        return admission_component.allocation()
    if profile=='keep-study':
        from . import preservation
        return preservation.allocation()
    if profile=='reserve-study':
        from . import reserve
        return reserve.allocation()
    if profile=='join-study':
        from . import sideband
        return sideband.allocation()
    if profile=='logic-study':
        return logic_pair.allocation()
    if profile in ('witnesses','pin-study'):
        module = witness if profile=='witnesses' else pin_report
        return module.allocation(list(pin_report.catalog().values()))
    if profile=='active-study':
        return active_inputs.allocation(pin_report.catalog())
    if profile=='partial-study':
        return partial.allocation(partial.parents())
    if profile in ('service0','service1'):
        return service_scope.generate.allocation(int(profile[-1]))
    if profile=='scope-study':
        return service_scope.allocation()
    if profile=='wave-study':
        return wave_study.allocation()
    if profile=='reduce-study':
        return reduction.allocation()
    raise ValueError('No open scorer for this study')


@lru_cache(maxsize=None)
def inventory(profile):
    items = {}
    require(profile in PROFILES,'Unsupported study')
    for slot in allocation(profile):
        trial = slot['trial']
        require(trial not in items,'Duplicate session')
        # The release includes only profiles bound to real public sessions.
        d = v.read(receiver.ROOT/profile/(trial+'.json'))
        require(d['slot']==slot,'Condition drift')
        items[trial] = slot
    require(set(items)=={p.stem for p in (receiver.ROOT/profile).glob('*.json')},'Missing rows')
    return items


def choices(profiles=PROFILES):
    """Merge repeated sessions only at a fixed condition, policy and limits."""
    groups = {}
    original = {s['task']:s for s in inventory('wave-study').values()} if set(profiles)&{'reduce-study','reserve-study'} else {}
    for profile in profiles:
        for trial,s in inventory(profile).items():
            base = s['condition']
            # Only collapse a documented alias with the same objective, scorer and bytes.
            if profile in ('reduce-study','reserve-study') and s['arm'].startswith('Z'):
                parent = original[s['task']]
                require(all(s[k]==parent[k] for k in ('initial','spec','verifier','kind','variant')),
                        'Different isolation objective')
                base = parent['condition']
            executor = s.get('executor','direct')
            key = v.api.digest(dict(condition=base,feedback=s['feedback'],limits=s['limits'],
                                    executor=executor))
            if key not in groups:
                groups[key] = dict(profile=profile,trial=trial,executor=executor,**{k:s[k] for k in (
                    'task','condition','feedback','limits','initial','spec')},sessions=0)
            row = groups[key]
            require(all(row[k]==s[k] for k in ('task','initial','spec')),'Ambiguous condition')
            row['sessions'] += 1
            row['base_condition'] = base
            row.setdefault('aliases',[])
            if s['condition']!=row['condition'] and s['condition'] not in row['aliases']:
                row['aliases'].append(s['condition'])
    for r in groups.values():
        if r['profile']=='mask-study':
            from .interaction_groups import lookup
            r['acceptance'] = lookup()[r['task']]
        yield r


def distinct_goals():
    # Select a single exemplar for each language. Keep all feedback policies
    # on that exemplar and do not aggregate its outcomes with the other spec.
    selected = {}
    for r in choices(('mask-study',)):
        if selected.setdefault(r['acceptance'],r['task'])==r['task']:
            yield r


@lru_cache(maxsize=1)
def _partials():
    return partial.parents()


def _make(profile,s,root,prefix):
    if profile in ('cells','pairs','encoding'):
        c = cells.generate.Cell(s['kind'])
        alt = s['arm']=='N'
        raw = dict(cells.controls.examples(c))[s['origin']]
        files = {k:root/k for k in ('spec.md','decision.json')}
        files['spec.md'].write_bytes((named.spec(c) if alt else c.spec()).encode())
        files['decision.json'].write_bytes(named.encode(c,raw) if alt else raw)
        g = named.Grader if alt else receiver.Grader
        return dict(task_id=c.name,deliverable='decision.json'),files,g(c,prefix),g.replay
    if profile=='mask-study':
        from . import masking
        return masking.materialize(s,root,prefix)
    if profile=='shrink-study':
        from . import shrink
        return shrink.materialize(s,root,prefix)
    if profile=='patch-study':
        from . import regressions
        return regressions.materialize(s,root,prefix)
    if profile=='component-study':
        from . import admission_component
        return admission_component.materialize(s,root,prefix)
    if profile in ('keep-study','executor-study'):
        from . import preservation
        return preservation.materialize(s,root,prefix)
    if profile=='join-study':
        from . import sideband
        return sideband.materialize(s,root,prefix)
    if profile=='logic-study':
        return logic_pair.materialize(s,root,prefix)
    if profile in ('witnesses','pin-study','active-study'):
        c = pin_report.catalog()[s['task']]
        if profile=='active-study':
            return active_inputs.materialize(c,s['arm'],root,prefix)
        return witness.materialize(c,root,prefix)
    if profile=='partial-study':
        return partial.materialize(_partials()[s['task']],s['arm'].startswith('R'),root,prefix)
    if profile in ('service0','service1','scope-study'):
        c = service_scope.contract.Contract(s['kind'],s['variant'])
        return service_scope.generate.materialize(c,s['origin'],root,prefix)
    if profile=='wave-study':
        return wave_study.session.materialize(wave_study.inventory()[s['task']],root,prefix)
    if profile in ('reduce-study','reserve-study'):
        return reduction.materialize(s,root,prefix)
    raise ValueError('Unknown binding')


def bind(profile,trial,root,prefix=None):
    """Trusted process only. Never mount the operator directory into an agent."""
    s = inventory(profile)[trial]
    root.mkdir(exist_ok=False)
    meta,files,grader,review = _make(profile,s,root,prefix)
    name = meta['deliverable']
    require(set(files)=={'spec.md',name} and meta['task_id']==s['task']
            and v.sha(files[name])==s['initial'] and v.sha(files['spec.md'])==s['spec'],
            'Generated artifact drift')
    from .assignment_guard import Guard,protect
    if isinstance(grader,Guard):
        return dict(s),meta,files,grader,review
    return dict(s),*protect(meta,files,grader,review)


def export(files,dest):
    dest.mkdir(exist_ok=False)
    for name,f in files.items():
        require(name==Path(name).name and name not in ('.','..',''),'Invalid file')
        (dest/name).write_bytes(f.read_bytes())
        require(v.sha(dest/name)==v.sha(f),'Copy failed')


def check(bound,src,root):
    """Independent local reproduction, never a submit or a recorded reward."""
    _,meta,_,g,replay = bound
    require(src.is_file() and src.stat().st_size<=65536,'Not a bounded regular file')
    root.mkdir(exist_ok=False)
    path = root/meta['deliverable']
    path.write_bytes(src.read_bytes())
    h = v.sha(path)
    grade = g.grade(path,root/'grade','terminal')
    require(grade['source_sha256']==h and grade['evaluation_role']=='terminal'
            and grade==replay(g,root/'grade','terminal',h),'Inconsistent result')
    return {k:grade[k] for k in ('source_sha256','category','verification_complete','reward')}


def recheck(profiles,prefix=None):
    """Generate every public workspace, freshly rerun every submitted file, including nulls."""
    for profile in profiles:
        submitted = 0
        slots = inventory(profile)
        for trial in slots:
            d = v.read(receiver.ROOT/profile/(trial+'.json'))
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                bound = bind(profile,trial,root/'operator',prefix)
                export(bound[2],root/'public')
                require(d['initial']=={p.name:p.read_bytes().decode()
                        for p in (root/'public').iterdir()},'Different public workspace')
                require(d['audit']['submitted']==('submission' in d),'Inconsistent delivery ledger')
                if 'submission' not in d:
                    continue
                f = root/'delivered'
                f.write_bytes(d['submission'].encode())
                actual = check(bound,f,root/'result')
                require(actual.items()<=d['terminal'].items(),'Local assessment diverged')
                submitted += 1
        yield dict(profile=profile,sessions=len(slots),submitted=submitted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(required=True,dest='action')
    catalog = cmd.add_parser('list')
    catalog.add_argument('--profile',choices=PROFILES)
    catalog.add_argument('--one-spec-per-goal',action='store_true',
                         help='mask-study only, keep both feedback arms on one exemplar')
    bulk = cmd.add_parser('recheck')
    bulk.add_argument('--profile',choices=PROFILES)
    bulk.add_argument('--prefix',type=Path)
    for op in ('prepare','check'):
        p = cmd.add_parser(op)
        p.add_argument('profile',choices=PROFILES)
        p.add_argument('trial')
        p.add_argument('path',type=Path)
        p.add_argument('--prefix',type=Path,help='Icarus installation prefix')
    args = parser.parse_args()
    if args.action=='recheck':
        for row in recheck([args.profile] if args.profile else PROFILES,args.prefix):
            print(json.dumps(row),flush=True)
        return
    if args.action=='list':
        if args.one_spec_per_goal and args.profile!='mask-study':
            parser.error('--one-spec-per-goal requires --profile mask-study')
        for r in distinct_goals() if args.one_spec_per_goal else choices([args.profile] if args.profile else PROFILES):
            print(json.dumps(r,sort_keys=True))
        return
    with TemporaryDirectory() as d:
        root = Path(d)
        bound = bind(args.profile,args.trial,root/'private',args.prefix)
        if args.action=='prepare':
            export(bound[2],args.path)
        else:
            print(json.dumps(check(bound,args.path,root/'recheck')))


if __name__=='__main__':
    main()
