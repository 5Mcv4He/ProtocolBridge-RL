"""A compact trial index over the published sessions. Does not reassign research eligibility."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest, freeze, read, require
from . import (clock_release, clock_rollover, consume, probe_results, production_diagnosis,
               production_results, sample_release, selection_industry, snapshots, stop_results,
               stream_delivery)

ROOT = stop_results.ROOT.parent.parent
PIN = '08124b397b5393a241dc85af7c5f39bc43b7395838c98d5785967ece3e85ecbe'
FIELDS = ('trial','study_role','family','activity','origin','config','joint','current_reward',
          'current_repair','untested','reviewed','submitted','reward','requests','tokens',
          'industrial_check','outside_panels')


def compiled(paths):
    root,*parts = paths
    stages = (consume.single(clock_release.table('summary')),sample_release.table('integration'),
              *(consume.single(module.table('integration')) for module in
                (production_diagnosis,stream_delivery,probe_results,stop_results)))
    rows = list(consume.rows(root,snapshots.CHANNELS.current,phase='V'))
    for path,info in zip(parts,stages,strict=True):
        rows.extend(consume.authenticated(path,info['ledger']))
    return rows


def coverage(submitted):
    """Earlier union already includes industrial scoring, rechecks and tool-specific roles."""
    selected = selection_industry.prior_trials()
    for name in ('pin-faults/industry','selection/industry','response-probes/summary',
                 'channel-change/accounting'):
        item = consume.single(read(ROOT/(name+'.jsonl')))
        info = item.get('industry',item)
        selected.update(info['added'])
        require(len(selected)==info['trial_bound'],'Unexpected prior coverage')
    jobs = info['total']
    for directory in ('clock-wave','sample-history/wave','sample-history/starts','sample-history/split',
                      'production-test/study','stream/study','probe-study','probe-study/stopping'):
        for r in read(ROOT/directory/'vcs.jsonl'):
            for tool,stage in (('VCS','compile'),('simv','run')):
                require(r[stage+'_exit']==0 and r[stage+'_seconds']>0,'Unconfirmed tool record')
                jobs[tool]['jobs'] += 1
                jobs[tool]['seconds'] += r[stage+'_seconds']
            trial = r.get('trial')
            if directory=='clock-wave' and r.get('delivery')==clock_rollover.BASE:
                trial = clock_rollover.TRIAL
            if trial:
                require(submitted[trial]==r['delivery'],'Wrong industrial candidate')
                selected.add(trial)
            else:
                require(directory=='clock-wave','No associated model delivery')
    return selected,dict(submissions=len(submitted),checked=len(selected),
                         distinct=len({submitted[t] for t in selected}),tools=jobs)


def costs(rows):
    summary = snapshots.CHANNELS.validate()[0]
    groups = [*summary['resources'].values(),consume.single(clock_release.table('summary'))['cost'],
              sample_release.table('results')['cost'],consume.single(production_results.table('results'))['cost']]
    for module in (production_diagnosis,stream_delivery,probe_results,stop_results):
        groups.append(consume.single(module.table('summary'))['cost'])
    keys = ('requests','tokens','cache','output','elapsed','request_s','grade_s',
            'peak_estimate_micro_cny','undiscounted_micro_cny')
    totals = {k:sum(item[k] for item in groups) for k in keys}
    require(all(totals[k]==sum(r[k] for r in rows) for k in keys[:4]),'Billing totals differ')
    return totals


def check(row,doc):
    require(doc['slot']['trial']==row['trial'] and
            all(row[k]==doc['audit'][k] for k in ('requests','tokens','submitted','reward')),
            'Wrong trial or receipt')
    require(('submission' in doc)==row['submitted'],'Missing delivery')
    if row['submitted']:
        require(fingerprint(doc['submission'])==doc['audit']['source'],'Edited submission')


def build(paths,out):
    rows = compiled(paths)
    by_id = {r['trial']:r for r in rows}
    require(len(by_id)==len(rows),'Repeated trial')
    submitted = {r['trial']:r['source'] for r in rows if r['submitted']}
    checked,industry = coverage(submitted)
    groups = []
    ids = set()
    for path in sorted(ROOT.rglob('records.jsonl')):
        if any((ROOT/k) in path.parents for k in ('capture','host','queue-budget')):
            continue  # Separate release and index extension.
        records = []
        for doc in read(path):
            t = doc['slot']['trial']
            r = by_id.pop(t)
            check(r,doc)
            require(all(doc['slot'][k]==r[k] for k in ('initial','spec','verifier','task')) and
                    doc['audit']['source']==r['source'],'Changed configuration')
            for call in doc['calls']:
                uid = call['response']['id']
                require(uid and uid not in ids,'Repeated response')
                ids.add(uid)
            item = dict(r,industrial_check=t in checked,outside_panels=r['eligibility']['outside_panels'])
            records.append([item[k] for k in FIELDS])
        groups.append(dict(file=path.relative_to(ROOT).as_posix(),sha256=digest(path),rows=records))
    require(not by_id,'Missing trials')
    totals = costs(rows)
    require(totals['requests']==len(ids),'Call discrepancy')
    meta = dict(fields=list(FIELDS),industry=industry,resources=totals)
    return freeze(out,[meta,*groups])


def extensions(latest):
    from . import capture_results,host_results,queue_results
    order = (capture_results,host_results,queue_results)
    require(latest is True or latest in ('capture','host','queue'),'Unknown release')
    return order[:{'capture':1,'host':2,'queue':3,True:len(order)}[latest]]


def batches(latest=False):
    records = consume.authenticated(ROOT/'trial-index.jsonl',PIN)
    meta = next(records)
    require(meta['fields']==list(FIELDS),'Schema drift')
    if latest:
        from itertools import chain
        pins = PIN
        for release in extensions(latest):
            extension = release.table('index')
            meta = next(extension)
            require(meta['fields']==list(FIELDS) and meta['prior']==pins,'Index mismatch')
            records = chain(records,extension)
            pins = release.PIN
    return meta,records


def query(*,latest=False,**filters):
    require(filters.keys()<=set(FIELDS),'Unsupported filter')
    for group in batches(latest)[1]:
        for data in group['rows']:
            row = dict(zip(FIELDS,data,strict=True))
            if all(row[k]==v for k,v in filters.items()):
                yield row


def trace(trial,*,latest=False):
    group,row = consume.single((g,dict(zip(FIELDS,data,strict=True))) for g in batches(latest)[1]
                               for data in g['rows'] if data[0]==trial)
    docs = consume.authenticated(ROOT/group['file'],group['sha256'])
    doc = consume.single(d for d in docs if d['slot']['trial']==trial)
    check(row,doc)
    return dict(record=row,transcript=doc)


def counts(rows):
    yes = sum(r['current_reward']==1 for r in rows)
    return dict(starts=len(rows),correct=yes,failed=sum(r['current_reward']==0 for r in rows),
                null=sum(r['current_reward'] is None for r in rows),
                submitted=sum(r['submitted'] for r in rows),complete=sum(r['reviewed'] for r in rows),
                raw_success=sum(r['reward']==1 for r in rows),repairs=sum(r['current_repair'] for r in rows),
                untested=sum(r['untested'] for r in rows),checked=sum(r['industrial_check'] for r in rows),
                outside_panels=sum(r['outside_panels'] for r in rows),
                configs=len({r['config'] for r in rows}),families=len({r['family'] for r in rows}),
                requests=sum(r['requests'] for r in rows),tokens=sum(r['tokens'] for r in rows))


def unsubmitted(*,latest=False):
    """Associate the last action with the stop reason and actual feedback delivery."""
    result = []
    seen = set()
    for group in batches(latest)[1]:
        docs = consume.authenticated(ROOT/group['file'],group['sha256'])
        for data,doc in zip(group['rows'],docs,strict=True):
            row = dict(zip(FIELDS,data,strict=True))
            check(row,doc)
            trial = row['trial']
            require(trial not in seen,'Duplicate trial')
            seen.add(trial)
            if row['submitted']:
                continue
            require(row['current_reward'] is None,'Scored a missing submission')
            trace = doc['trace']
            last = trace[-1] if trace else None
            tool = last['action'].get('tool') if last else None
            tests = [e for e in trace if e['executed'] and e['action'].get('tool')=='test']
            def passed(test):
                return test['observation'].get('status')=='PASS'
            result.append(dict(trial=trial,study=row['study_role'],family=row['family'],
                               config=row['config'],complete=row['reviewed'],stop=doc['audit']['stop'],
                               last_tool=tool,executed=last['executed'] if last else None,
                               delivered=last['observation_delivered'] if last else None,
                               last_test=last['observation']['status'] if tool=='test' and last['executed'] else None,
                               any_pass=any(map(passed,tests)),
                               seen_pass=any(passed(t) and t['observation_delivered'] for t in tests)))
    totals = report(latest=latest)['stage']
    require(len(seen)==totals['starts']==len(result)+totals['submitted'],'Missing session')
    return result


def audit(*,latest=False):
    """Read every published archive once, without EDA, API access or a prebuilt joint ledger."""
    meta,groups = batches(latest)
    files,seen,replies = set(),set(),set()
    actual = Counter()
    for group in groups:
        path = ROOT/group['file']
        require(path not in files and not path.is_symlink(),'Repeated or linked archive')
        files.add(path)
        docs = consume.authenticated(path,group['sha256'])
        for data,doc in zip(group['rows'],docs,strict=True):
            row = dict(zip(FIELDS,data,strict=True))
            check(row,doc)
            require(row['trial'] not in seen,'Duplicate trial ID')
            seen.add(row['trial'])
            for call in doc['calls']:
                uid = call['response']['id']
                require(uid and uid not in replies,'Duplicate response ID')
                replies.add(uid)
            require(len(doc['calls'])==row['requests'],'Lost call')
            actual.update({k:doc['audit'][k] for k in ('requests','tokens','submitted')})
    require(all(actual[k]==meta['resources'][k] for k in ('tokens','requests')) and
            actual['submitted']==meta['industry']['submissions'] and
            len(seen)==report(latest=latest)['stage']['starts'],'Incorrect archive accounting')
    return dict(actual,files=len(files),trials=len(seen),unique_responses=len(replies))


def report(*,latest=False):
    meta,groups = batches(latest)
    rows = list(query(latest=latest))
    totals = counts(rows)
    release = extensions(latest)[-1] if latest else stop_results
    ref = consume.single(release.table('integration'))['census']
    require(len({r['trial'] for r in rows})==totals['starts']==ref['stage'] and
            totals['complete']==ref['stage_reviewed'] and totals['correct']==ref['current_stage']['1']
            and totals['submitted']==ref['stage_submitted']==meta['industry']['submissions']
            and totals['checked']==meta['industry']['checked'] and totals['repairs']==ref['repairs']
            and totals['requests']==ref['requests'] and totals['tokens']==ref['tokens'],'Rollup drift')
    by = {}
    for field in ('study_role','activity','family','origin','joint'):
        cells = defaultdict(list)
        for r in rows:
            cells[r[field]].append(r)
        by[field] = {str(k):counts(block) for k,block in cells.items()}
    return dict(stage=totals,history=ref,files=sum(1 for _ in groups),by=by,
                resources=meta['resources'],industry=meta['industry'])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--latest',action='store_true',help='Include all published follow-up panels')
    commands = cli.add_subparsers(dest='action',required=True)
    rollup = commands.add_parser('summary')
    rollup.add_argument('--by',choices=('study_role','activity','family','origin','joint'))
    commands.add_parser('audit')
    commands.add_parser('unsubmitted',help='List final actions and observed public passes without a submission')
    commands.add_parser('trace').add_argument('trial')
    select = commands.add_parser('list')
    for k in ('study_role','family','activity','origin','trial','config','joint'):
        select.add_argument('--'+k.replace('_','-'))
    select.add_argument('--outcome',choices=('success','failure','null','withdrawn'))
    for k in ('current_repair','industrial_check','outside_panels'):
        select.add_argument('--'+k.replace('_','-'),action='store_true',default=None)
    rebuild = commands.add_parser('verify')
    rebuild.add_argument('out',type=Path)
    rebuild.add_argument('inputs',type=Path,nargs=7,
                         metavar='PATH',help='Root, then clock, sample, production, stream, probe and stop ledgers')
    args = cli.parse_args()
    if args.action=='summary':
        result = report(latest=args.latest)
        grouped = result.pop('by')
        if args.by:
            result[args.by] = grouped[args.by]
        print(json.dumps(result,indent=2))
    elif args.action=='unsubmitted':
        for item in unsubmitted(latest=args.latest):
            print(json.dumps(item))
    elif args.action=='audit':
        print(json.dumps(audit(latest=args.latest)))
    elif args.action=='trace':
        print(json.dumps(trace(args.trial,latest=args.latest)))
    elif args.action=='verify':
        require(not args.latest,'Use capture_results to rebuild the extension')
        require(build(args.inputs,args.out)==PIN,'Rebuild mismatch')
        print(PIN)
    else:
        options = {k:v for k,v in vars(args).items() if k in FIELDS and v is not None}
        if args.outcome:
            options['current_reward'] = dict(success=1,failure=0,null=None,withdrawn=0)[args.outcome]
            if args.outcome=='withdrawn':
                options['reward'] = 1
        for row in query(latest=args.latest,**options):
            print(json.dumps(row))
