"""Audit released and follow-up cohorts in one conservative provenance graph."""
import argparse
from collections import Counter
from pathlib import Path

from research.phase_iv import delivery, suite
from . import consumer, inventory, report, planner, preservation
from .matched import require,v,fingerprint

FAMILY = dict(stereo_mailbox='stereo',scan_shadow='scan',display_boundary='pixel',
              page_acyclic='page',pin_atpg='pin',burst_audit='burst')
ROLES = dict(pilot='pilot',controller='calibration',patterns='calibration',
             cones='decomposition',capacity='adaptive',**{'matched-r1':'benchmark'},
             repeat='calibration',workspace='research',reserve='reserved',progress='research',trailer='derived',missing='calibration',timing='timing_calibration',brief='adaptive',prior='historical_replication',trim='adaptive',sweep='derived',guide='adaptive',distance='adaptive',terms='adaptive')


def material(name, r, d):
    slot = d['slot']
    file = d['task']['deliverable']
    require(slot['initial']==fingerprint(d['initial'][file]) and
            slot['spec']==fingerprint(d['initial']['spec.md']),'Changed start')
    family = inventory.TEAM.get(slot['kind'],slot['kind'])
    origin = slot['origin']
    if name=='prior':
        from . import revisit_iii
        family,activity,_ = revisit_iii.TRACKS[slot['study']]
        role,ability = revisit_iii.ROLES[family]
    elif family=='io_envelope':
        role = 'synchronous I/O'
        ability = 'signed hold, setup and mode correlation'
    elif family=='byte_walk':
        role = 'command to byte-peripheral master'
        ability = 'sparse lane mapping, downstream wait, error and readback'
    else:
        role,ability,_ = suite.CAPABILITIES[FAMILY[family]]
    if name in ('timing','guide','terms'):
        activity = ('timing_constraints' if origin=='blank' else
                    'completion' if origin in ('inputs','outputs') else 'constraint_debug')
    elif name in ('trim','distance'):
        activity = dict(blank='pattern_generation',rewrite='pattern_repair',
                        trim='subsequence_compaction')[origin]
        ability = 'detect all pin faults at minimum test length'
    elif name in ('trailer','sweep'):
        activity = 'failure_repair'
    elif name in ('repeat','missing'):
        activity = ('implementation' if origin=='design' else 'failure_repair' if origin=='model_failure' else
                    'control_repair' if family=='stereo_mailbox' else
                    'pattern_generation' if origin=='blank' else
                    'pattern_repair' if family=='pin_atpg' else 'module_repair')
    elif name!='prior' and file.endswith('.json'):
        activity = origin
        ability = dict(detect='fault activation',isolate='signature separation',
                       minimum='minimum signature separation',predict='response projection',
                       cover='pin coverage',compact='test compaction',
                       joint='compaction and response projection')[origin]
    elif name!='prior':
        activity = dict(design='implementation',scaffold='completion',
                        compound='multi_repair').get(origin,'single_repair')
    config = delivery.configuration(slot,file)
    if slot.get('policy') in ('counts','remaining','checked','both','fault_map','event','labels'):
        config = v.api.digest([config,slot['policy'],slot['adapter']])
    if name=='prior':
        config = v.api.digest([slot['condition'],slot['feedback'],slot['limits'],'direct'])
    group = 'io_patch_av4_i_00' if name in ('timing','guide','terms') else family
    task = dict(task=r['task'],keep_together=group,file=file)
    record = dict(r,candidate=r.get('candidate',False),cohort=name,trace=d['trace'],submission=d.get('submission'))
    reserve = name=='reserve'
    if reserve:
        record['candidate'] = False
    usage = [r.get('disposition','interrupted')]
    if r['repair']:
        usage.append('retested_repair')
    row = dict(r,phase='IV.5',cohort=name,domain=role,role=role,capability=ability,base=r['task'],
               status='followup',study_role=ROLES[name],arm=slot['arm'],activity=activity,
               family=family,origin=origin,initial=slot['initial'],verifier=slot['verifier'],
               runtime=r.get('executor','direct'),config=config,provider=d['provider'],model=d['model'],
               spec=slot['spec'],file=file,tests=d['audit']['tests'],actions=len(d['trace']),
               feedback=slot.get('policy',slot['feedback']),complexity=None,
               candidate=record['candidate'],usage=usage,exclude=['reserved'] if reserve else [])
    if name=='terms':
        row.update(display=slot['display'])
    if name=='distance':
        row.update(distance=slot['distance'],matched_pair=slot['pair'])
    if name=='missing':
        row.update(reference=slot['reference'],test_policy=slot['test_policy'])
    parents = {slot['parent']} if name=='trailer' else {slot['parent_trial']} if slot.get('parent_trial') else set()
    if name in ('trim','sweep'):
        row.update(parent_trial=slot['parent_trial'])
    if name=='prior':
        row.update(reference_trial=slot['reference_trial'],study=slot['study'])
        parents.add(slot['reference_trial'])
    return row,(task,record,'followup',d['initial'],parents)


def additions(names):
    seen = set()
    for name in names:
        manifest = v.read(consumer.ROOT/(name+'.json'))
        rows = []
        n = len(seen)
        for r,d in consumer.read(name,seen):
            rows.append(r)
            yield material(name,r,d)
        require(report.counts(rows)==manifest['counts'] and len(seen)-n==manifest['requests'],
                'Cohort drift')


def assess(rows):
    phase = [r for r in rows if r['phase']=='IV.5']
    current = [r for r in rows if r['status']=='current']
    grouped = report.strata(current,['config'])
    prior = set(grouped)
    changes = Counter()
    live_nulls = {k for k,g in grouped.items() if all(r['reward'] is None for r in g)}
    original = {}
    for r in phase:
        if r['cohort']=='repeat':
            require((r['config'],) in prior,'Unknown baseline')
        if r['cohort']=='missing' and r['test_policy']=='original':
            require(r['reference']==r['config'] and (r['config'],) in live_nulls,'Invalid null replay')
            original[r['config']] = r['reward']
        if (r['config'],) in prior:
            grouped[r['config'],].append(r)
    for g in grouped.values():
        changes[len(g)] += 1
    return dict(phase=report.counts(phase),history=report.counts(rows),
                by_cohort={k[0]:report.counts(g) for k,g in report.strata(phase,['cohort']).items()},
                new_configs=len({r['config'] for r in phase}-{k[0] for k in prior}),
                prior_configs_after_repeats=changes,
                original_revisits=len(original),original_binary=sum(x is not None for x in original.values()),
                unresolved_after_all=[k[0] for k,g in sorted(grouped.items())
                                      if all(r['reward'] is None for r in g)],
                starts=len({(r['spec'],r['initial'],r['verifier']) for r in phase}),
                families=Counter(r['family'] for r in phase),contracts=len({r['task'] for r in phase}))


def gaps(rows):
    valid = [r for r in rows if r['status'] in ('current','followup','open-study','paused')]
    for k,g in report.strata(valid,['config','provider','model']).items():
        r = g[0]
        quarantine = any(x['status']=='paused' or x.get('study_role')=='reserved' for x in g)
        reasons = planner.diagnose(g)
        action = ('exclude' if quarantine else 'review' if 'review_null' in reasons or
                  'review_public_gap' in reasons else 'inspect_transfer' if len(g)>=5 else 'compare')
        yield dict(config=k[0],provider=k[1],model=k[2],status=r['status'],task=r['task'],
                   family=r['family'],origin=r['origin'],joint=r['joint'],action=action,
                   reasons=reasons,trials=[x['trial'] for x in g],**report.counts(g))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ('combined','study','released','out'):
        cli.add_argument(k,type=Path)
    cli.add_argument('--cohorts',nargs='+',choices=list(ROLES),default=list(ROLES))
    args = cli.parse_args()
    rows, totals = inventory.collect(args.combined,args.study,args.released,
                                     extra=additions(args.cohorts))
    by_trial = {r['trial']:r for r in rows}
    for r in rows:
        if r['phase']=='IV.5' and r['cohort']=='trim' and r['origin']!='blank':
            parent = by_trial[r['parent_trial']]
            require(parent['reward']==1 and parent['task']==r['task'] and
                    parent['source']==r['initial'] and parent['joint']==r['joint'],
                    'Unverified overlong test')
        if r['phase']=='IV.5' and r['cohort']=='prior':
            base = by_trial[r['reference_trial']]
            require(base['status']=='open-study' and base['phase']=='III' and
                    all(r[k]==base[k] for k in ('condition','config','task','initial','verifier',
                                                 'spec','file','feedback','limits','joint')),
                    'Changed historical comparison')
        if r['phase']=='IV.5' and r['cohort'] in ('trailer','sweep'):
            parent = by_trial[r['parent_trial'] if r['cohort']=='sweep' else r['trial'].split('-',2)[2]]
            require(parent['reward']==0 and parent['task']==r['task'] and
                    parent['source']==r['initial'] and parent['joint']==r['joint'],
                    'Unverified repair origin')
    from . import structure
    structure.enrich(rows)
    report.build(rows,totals,args.out)
    report.write(args.out/'dimensions.jsonl',structure.matrix(rows))
    report.write(args.out/'queue.jsonl',gaps(rows))
    from . import effects
    if 'repeat' in args.cohorts:
        report.write(args.out/'revisit.jsonl',effects.revisit(rows))
    from . import eligibility,historical
    result = assess(rows)
    v.save(args.out/'paired.json',historical.panel(rows))
    result['eligibility'],decisions = eligibility.review(rows,totals)
    report.write(args.out/'eligibility.jsonl',decisions)
    result['stability'] = effects.repeatability([r for r in rows if r['phase']=='IV.5'])
    result['edit_audit'] = preservation.summary([n for n in args.cohorts
                                                if n in ('patterns','cones','progress')])
    v.save(args.out/'joint.json',result)


if __name__=='__main__':
    main()
