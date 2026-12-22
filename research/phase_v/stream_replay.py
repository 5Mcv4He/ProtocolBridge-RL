"""Reproduce ownership tests on the original public, terminal and review paths."""
from collections import Counter, defaultdict
from itertools import combinations

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze, require
from task_families.stream_ownership import fixture
from . import (consume, production_results as study, sample_industry, sample_metrics, sample_wave,
               semantics, stream_audit, stream_wave as wave)

DATA = study.DATA.parent.parent/'stream'/'study'
PLAN = 'f9d8d7f3d5281ddb222c5d6f5bc01a3afe3fa081002f43043876527cc38d7698'


def examples(folder,entries,pins,prefix):
    """Pair every contradictory public pass with its terminal counterexample."""
    docs = study.documents(folder,entries,pins,wave)
    yield from sample_industry.stimuli(docs,entries,prefix,fixture,'probes')


def industrial(folder,pins,prefix):
    vcs = list(consume.authenticated(folder/'vcs.jsonl',pins['vcs']))
    for (info,_,_),r in zip(examples(folder,wave.index(),pins,prefix),vcs,strict=True):
        require(info.items()<=r.items(),'Changed industrial input')
        sample_industry.verify(info,r)
    return dict(runs=len(vcs),trials=len({r['trial'] for r in vcs}),
                deliveries=len({r['delivery'] for r in vcs}),
                compile_seconds=sum(r['compile_seconds'] for r in vcs),
                run_seconds=sum(r['run_seconds'] for r in vcs))


def delta(p,start,text,prefix):
    """Compare full terminal histories only where both versions resolve every pin."""
    width = 1 if p.observer else sum(w for w,_ in p.outputs)
    expected = [r[-width:] for r in stream_audit.score.material(p,'terminal')[1].splitlines()]
    try:
        after = stream_audit.trace(p,text,prefix)
        before = stream_audit.trace(p,p.source(start),prefix)
    except ValueError as e:
        if str(e)!='Indeterminate observation':
            raise
        return dict(indeterminate=True)
    return dict(stream_audit.changes(before,after,expected),
                behavior=semantics.key(p.name,after))


def revisions(entry,doc,prefix):
    bank,item,s,p = entry
    grade = bank.engine.Grade(p,prefix)

    def measure(text,expected):
        require(fingerprint(text)==expected,'Revision mismatch')
        result = sample_wave.grade(grade,type(grade).replay,text,item['file'])
        return dict(assigned=result,source=expected)

    edits = [dict(measure(e['action']['content'],e['observation']['source_sha256']),
                  action=e['action_index']) for e in doc['trace']
             if e['executed'] and e['action']['tool']=='edit']
    first = edits[0]['action'] if edits else None
    exposed = any(e['action_index']<first and e['executed'] and e['observation_delivered']
                  and e['action']['tool']=='test' for e in doc['trace']) if edits else False
    final = None
    if 'submission' in doc:
        text = doc['submission']
        final = measure(text,doc['audit']['source'])
        require(final['assigned']['reward']==doc['audit']['reward'] and
                (not edits or edits[-1]['source']==final['source']),'Final replay mismatch')
        if bank.stem=='stream' and final['assigned']['category'] in ('pass','transition_mismatch'):
            if s['origin']!='design':
                change = delta(p,s['origin'],text,prefix)
                if 'remaining' in change:
                    require((change['remaining']==0)==bool(doc['audit']['reward']),'Pin disagreement')
                final['change'] = change
    return dict(trial=doc['slot']['trial'],edits=edits,final=final,test_before_first_edit=exposed)


def triplets(rows):
    cells = defaultdict(dict)
    for r in rows:
        if r['stem']=='stream':
            key = r['family'],r['role'],r['wave'],r['origin']
            require(r['rule'] not in cells[key],'Repeated stream rule')
            cells[key][r['rule']] = r
    for (family,role,wave_id,start),cell in sorted(cells.items()):
        block = list(cell.values())
        require(set(cell)==set(stream_audit.design.RULES[family]) and
                len({r['spec'] for r in block})==3 and
                len({r['initial'] for r in block})==(3 if start=='state' else 1),
                'Unexpected specification or starter')
        yield dict(family=family,role=role,wave=wave_id,start=start,
                   correct=sum(r['reward']==1 for r in block),
                   first_correct=sum(r['first_correct'] for r in block),
                   before_feedback=all(r['clean_first'] for r in block),
                   trials={k:r['trial'] for k,r in cell.items()})


def report(rows,out,meters):
    groups = list(triplets(rows))
    require(len(groups)==72,'Rule triplet missing')
    matrix = defaultdict(dict)
    changes = defaultdict(Counter)
    for r in rows:
        if r['stem']!='stream':
            continue
        key = r['wave'],r['family'],r['role'],r['rule']
        matrix[key][r['origin']] = r['reward']==1
        end = r['cross']['final']
        if not end or 'change' not in end:
            continue
        z = end['change']
        counts = changes[r['origin']]
        if 'indeterminate' in z:
            counts['indeterminate'] += 1
            continue
        counts['resolved'] += 1
        counts['first_cleared'] += z['first_cleared']
        counts['regression'] += int(z['regressed']>0)
        counts['cleared_but_regressed'] += int(z['first_cleared'] and z['regressed']>0)
        counts['correct'] += int(z['remaining']==0)
    require(len(matrix)==36 and all(len(d)==6 for d in matrix.values()),'Start missing')
    matched = {}
    for a,b in combinations(stream_audit.design.STARTS,2):
        matched[a+'/'+b] = Counter('both' if d[a] and d[b] else a if d[a] else b if d[b]
                                    else 'neither' for d in matrix.values())
    result = dict(total=sample_metrics.counts(rows),cost=study.cost(rows,meters),
                  triplets=freeze(out/'triplets.jsonl',groups),changes=changes,matched=matched,
                  meters=freeze(out/'meters.jsonl',meters),
                  rules={k:Counter(g['correct'] for g in groups if g['start']==k)
                         for k in stream_audit.design.STARTS})
    result['first'] = {}
    for start in stream_audit.design.STARTS:
        g = [x for x in groups if x['start']==start]
        clean = [x for x in g if x['before_feedback']]
        result['first'][start] = dict(triples=len(g),all_correct=sum(x['first_correct']==3 for x in g),
                                      clean=len(clean),clean_correct=sum(x['first_correct']==3 for x in clean))
    result['by_role'] = {}
    for label in ('device','scoreboard'):
        result['by_role'][label] = {k:sample_metrics.counts([r for r in rows if r['role']==label
                                                             and r['origin']==k])
                                    for k in stream_audit.design.STARTS}
    for field in ('role','family','origin','activity'):
        result[field] = {k:sample_metrics.counts([r for r in rows if r[field]==k])
                         for k in sorted({r[field] for r in rows})}
    return result


def counterfactual(entry,text,prefix):
    """Could this same submission have satisfied a different scheduler?"""
    bank,item,s,p = entry
    require(bank.stem=='stream','Expected an ownership implementation')
    matches = []
    for mode in stream_audit.design.RULES[p.family]:
        if mode==p.mode:
            continue
        alternate = stream_audit.design.Stream(p.family,mode,p.observer)
        require(alternate.header==p.header,'Different interface')
        grade = bank.engine.Grade(alternate,prefix)
        verdict = sample_wave.grade(grade,type(grade).replay,text,item['file'])
        if verdict['reward']==1:
            matches.append(mode)
    require(len(matches)<=1,'Contradictory accepted rules')
    return matches


def audit(folder,pins,prefix,seen):
    entries = wave.index()
    require(pins['plan']==PLAN,'Unknown session schedule')
    rows,meters = [],[]
    initial = len(seen)
    for ref,jobs in study.sample_release.batches(folder,pins,list(wave.blocks(entries))):
        block,cost = sample_wave.batch(folder/'sessions',ref,[dict(j,parent=None) for j in jobs],
                                       seen,entries,prefix)
        meters.append(dict(cost,batch=ref['batch']))
        for r,j in zip(block,jobs,strict=True):
            p = entries[j['config']][3]
            role = ('probe' if j['stem']=='probes' else
                    'scoreboard' if p.observer else 'device')
            rows.append(dict(r,arm=j['arm'],batch=ref['batch'],window=ref['batch'],role=role,
                             component='stream-ownership-1',phase='V',panel='ownership',
                             current_reward=r['reward'],current_repair=r['repair'],rule=j['rule'],
                             study_role='ownership_research',parent_trial=None,
                             eligibility=dict(outside_panels=False,reason='shared_scheduler')))
    require(len(seen)-initial==sum(r['requests'] for r in rows),'Unlinked service response')
    for r,(j,d) in zip(rows,study.documents(folder,entries,pins,wave),strict=True):
        require(r['trial']==j['trial'],'Enrollment changed')
        entry = entries[j['config']]
        x = revisions(entry,d,prefix)
        end = x['final']
        if end and r['stem']=='stream' and end['assigned']['category'] in ('transition_mismatch','pass'):
            r['other_matches'] = counterfactual(entry,d['submission'],prefix)
            require(not r['other_matches'] or r['reward']==0,'Accepted two scheduling policies')
        r['first_correct'] = bool(x['edits']) and x['edits'][0]['assigned']['reward']==1
        r['clean_first'] = bool(x['edits']) and not x['test_before_first_edit']
        r['cross'] = dict(x,config=r['config'])
    return rows,meters
