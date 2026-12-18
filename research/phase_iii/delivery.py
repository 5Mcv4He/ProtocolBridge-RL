"""Build a versioned public data slice only after replaying the selected cohorts."""
import argparse
from functools import lru_cache
from pathlib import Path
from shutil import copyfile
import json

from . import (reader, cells, receiver, contrast, fifo_study, service_study,
               scope_study, witness_study, partial_study, wave_review, active_study)
from .exchange import require,v
from .receiver import ROOT


def rows(cohort):
    path = ROOT/cohort
    if cohort=='fifo':
        return fifo_study.review(path)
    if cohort=='cells':
        return receiver.review(path,list(receiver.assignment()))
    if cohort in ('pairs','encoding'):
        return contrast.read_pairs(path,cohort=='encoding')
    if cohort in ('witnesses','pin-study'):
        return witness_study.audit(path,cohort=='pin-study')
    if cohort=='partial-study':
        return partial_study.audit(path)
    if cohort in ('service0','service1'):
        return service_study.audit(path,list(service_study.generate.allocation(int(cohort[-1]))))
    if cohort=='scope-study':
        return scope_study.audit(path)
    if cohort=='wave-study':
        return wave_review.audit(path)
    if cohort=='active-study':
        return active_study.audit(path)
    if cohort in NEW:
        from importlib import import_module
        return import_module('.'+NEW[cohort],__package__).audit(path)
    raise ValueError('Unknown cohort')


@lru_cache(maxsize=1)
def earlier():
    from research.phase_ii.report import load
    past = {}
    for r in load()[0]:
        require(past.setdefault(r['task'],r['keep_together'])==r['keep_together'],'Different roots')
    return past


def describe(cohort,row):
    if cohort in ('fifo','fifo-objective','generated','router-repair'):
        group = earlier()[row['task']]
        if cohort in ('fifo','fifo-objective'):
            return 'shortest_exchange','queue','sequence_repair',group
        activity = 'rtl_repair' if row['origin'] else 'rtl_design'
        return row['task'],'bus_controller',activity,group
    if cohort=='patch-study':
        family = {'keep-study':'sampled_receiver','scope-study':'lin_service',
                  'join-study':'sampled_service'}[row['profile_source']]
        return row['kind'],family,'nearest_regression','sampled_service'
    if cohort=='mask-study':
        return row['kind'],'sampled_service','interaction_witness','sampled_service'
    if cohort=='shrink-study':
        return row['kind'],'lin_service','trace_deletion','lin_service'
    if cohort in ('keep-study','executor-study'):
        return row['kind'],'sampled_receiver','regression_repair','sampled_receiver'
    if cohort in ('join-study','component-study'):
        return row['kind'],'sampled_service','policy_repair','sampled_service'
    if cohort in ('reduce-study','reserve-study'):
        activity = 'shortening' if row['arm'][0]=='R' else 'diagnostic_sequence'
        return row['kind'],'lin_service',activity,'lin_service'
    if cohort in ('service0','service1','scope-study','wave-study'):
        activity = 'diagnostic_sequence' if cohort=='wave-study' else 'policy_repair'
        return row['kind'],'lin_service',activity,'lin_service'
    activity = 'logic_repair' if cohort in ('cells','pairs','encoding','logic-study') else 'defect_detection'
    if cohort=='partial-study' and row['arm'].startswith('R'):
        activity = 'test_repair'
    return row['kind'],'sampled_receiver',activity,'sampled_receiver'


def entry(cohort,z,d):
    obj,family,activity,group = describe(cohort,z)
    measures = reader.check(d,set())
    reviewed = not measures['interrupted']
    exclude = [] if z['reward'] in (0,1) else [
        'resource_interruption' if not reviewed else z['category']]
    candidate = reviewed and not exclude and z['reward']==1
    repair = bool(candidate and z['repair_opportunity_chain'])
    require(repair==measures.pop('repair'),'Discrepant repair history')
    fields = ('task','condition','feedback','trial','arm','limits','origin','reward','category',
              'source','requests','seconds','grade_seconds')
    usage = ['interaction'] if reviewed else ['interruption_review']
    if candidate:
        usage.append('correct_delivery')
    if repair:
        usage.append('retested_repair')
    if z['reward']==0:
        usage.append('confirmed_failure')
    return dict({k:z[k] for k in fields},**measures,cohort=cohort,activity=activity,object=obj,
                family=family,keep_together=group,model=d['model'],provider=d['provider'],
                repair=repair,candidate=candidate,reviewed=reviewed,exclude=exclude,usage=usage,
                first=z.get('first'),after_cap_changes=z.get('after_cap_changes'),
                public_regression=z.get('regression_observed'),file=d['task']['deliverable'])


CORE = ('fifo','cells','pairs','encoding','witnesses','pin-study','service0','service1','scope-study')
NEW = {'fifo-objective':'fifo_objective',
       'patch-study':'patch_study',
       'executor-study':'executor_review',
       'shrink-study':'shrink_study',
       'generated':'generated_study',
       'router-repair':'routing_outcomes',
       'mask-study':'masking_study',
       'component-study':'component_study',
       'keep-study':'preservation_study','logic-study':'logic_study','join-study':'sideband_study',
       'reduce-study':'reduction_study','reserve-study':'reserve_study'}
EXTRA = ('partial-study','wave-study','active-study',*NEW)


def extend(r,z,cohorts):
    # A shared endpoint or sampling component joins the two older families.
    if {'patch-study','mask-study','join-study','component-study'}.intersection(cohorts) and r['family'] in ('sampled_receiver','lin_service'):
        r['keep_together'] = 'sampled_service'
    if r['cohort']=='patch-study':
        r.update(acceptance=z['acceptance'],parent_profile=z['profile_source'],distance=z['distance'])
    if r['cohort']=='executor-study':
        r.update(executor=z['executor'],paired_start=z['paired_start'])
    if r['cohort']=='mask-study':
        from .interaction_groups import lookup
        r['acceptance'] = lookup()[r['task']]
    base = r['condition']
    if r['cohort'] in ('reduce-study','reserve-study') and r['arm'].startswith('Z'):
        from . import suite
        match = next(s for s in suite.inventory('wave-study').values() if s['task']==r['task'])
        require(all(z[k]==match[k] for k in ('spec','initial','verifier','kind','variant')),
                'Unproven alias')
        base = match['condition']
    r.update(base_condition=base,spec=z['spec'],start=z['initial'])



def export(dest,include=(),*,full=False):
    if full:
        require(not include,'Full inventory does not accept a subset')
        include = EXTRA
    require(len(set(include))==len(include) and set(include)<=set(EXTRA),'Unknown or repeated study')
    cohorts = CORE+tuple(k for k in EXTRA if k in include)
    dest.mkdir(parents=True,exist_ok=False)
    script = dest/'reader.py'
    extended = bool(set(cohorts)&NEW.keys())
    archive = Path(__file__).parent/'archive'
    source = Path(reader.__file__) if full else archive/('reader_953.py' if extended else 'reader_667.py')
    copyfile(source,script)
    table = dest/'study.jsonl'
    conditions = set()
    n = calls = 0
    with table.open('x',encoding='utf-8') as out:
        for cohort in cohorts:
            for z in rows(cohort):
                d = v.read(ROOT/cohort/(z['trial']+'.json'))
                r = entry(cohort,z,d)
                if extended:
                    extend(r,z,cohorts)
                if full:
                    r.update(reader.signals(d))
                conditions.add(r['condition'])
                n += 1
                calls += r['requests']
                print(json.dumps(dict(evaluation=r,record=d),sort_keys=True,
                                 ensure_ascii=False,separators=(',',':')),file=out)
    manifest = dest/'manifest.json'
    index = dict(schema='engineering-observations-2' if full else 'engineering-observations-1',cohorts=cohorts,records=n,
                 conditions=len(conditions),requests=calls,reader=v.sha(script),table=v.sha(table))
    manifest.write_text(json.dumps(index,sort_keys=True,indent=2)+'\n')
    pin = v.sha(manifest)
    require(sum(1 for _ in reader.load(dest,pin))==n,'Consumer failed')
    return pin


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--include',action='append',default=[],choices=EXTRA)
    parser.add_argument('--full',action='store_true')
    args = parser.parse_args()
    print(export(args.dest,args.include,full=args.full))
