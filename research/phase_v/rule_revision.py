"""Reconcile the paired historical cohort after later corrections to the terminal score."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import require,freeze,digest
from . import consume,first_edit,ladders,observed_rules as original,pin_report,selection_report


def grade(bank,job,text,path,prefix,review=pin_report.review):
    if text is None:
        return dict(source=None,reward=None,stage='missing')
    path.write_bytes(text.encode())
    pin = digest(path)
    grader = bank.engine.Grade(job,prefix)
    for role in ('terminal','heldout'):
        result = grader.evaluate(path,role)
        require(result['source_sha256']==pin==digest(path),'Changed candidate')
        if result['reward']!=1:
            require(result['reward']==0 or result['category']=='invalid_submission','No functional result')
            return dict(source=pin,reward=result['reward'],stage=role,category=result['category'])
    verdict = review.apply(dict(task=job.name),path,dict(result,source=pin),prefix)
    require(verdict['reward'] in (0,1) and digest(path)==pin,'Inconclusive revision')
    return dict(source=pin,reward=verdict['reward'],stage='review',category=verdict['category'])


def recheck(root,prefix,version=pin_report.V,review=pin_report.review):
    ledger = {r['trial']:r for r in consume.rows(root,version.current,phase='V')}
    pairs,docs = first_edit.inputs()
    bank_map = {d.name:(b,d) for b,p,q in first_edit.response.rp.pairs() for d in (p,q)}
    records = selection_report.data('first')
    selection_report.history(records)
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'target.sv'
        for record in records:
            t = record['trial']
            r = ledger[t]
            doc = docs.pop(t)
            bank,d = bank_map[r['task']]
            text,idx,tested = first_edit.first(doc)
            require(record['task']==r['task'] and record['origin']==r['origin'] and
                    idx==record['first_action'] and tested==record['prior_test'] and
                    r['initial']==first_edit.fingerprint(d.source(r['origin'])) and
                    r['spec']==first_edit.fingerprint(d.spec()),'Wrong cohort')
            before = grade(bank,d,text,path,prefix,review)
            after = grade(bank,d,doc.get('submission'),path,prefix,review)
            require(before['source']==record['first']['source'] and
                    after['source']==record['final']['source']==r['source'] and
                    after['reward']==r['current_reward'],'Unexpected change at '+t)
            yield dict(trial=t,first=before,final=after)
    require(not docs and len(pairs)*2==len(records),'Incomplete cohort')


def join(root,checks,version=pin_report.V):
    """Keep diagnostic traces separate from the complete verdict at each edit."""
    pairs = list(consume.authenticated(selection_report.release.DATA/'results'/'observed-rules.jsonl',
                                        first_edit.response.OBSERVED))
    ledger = {r['trial']:r for r in consume.rows(root,version.current,phase='V')}
    original_checks = selection_report.data('first')
    selection_report.history(original_checks)
    table = {}
    for rec,probe in zip(checks,original_checks,strict=True):
        trial = rec['trial']
        row = ledger[trial]
        require(trial==probe['trial'] and trial not in table and row['task']==probe['task']
                and rec['final']['reward']==row['current_reward']
                and rec['final']['source']==row['source'],'Trial mismatch')
        for point in ('first','final'):
            result = rec[point]
            category = result.get('category')
            stage = result['stage']
            require(result['source']==probe[point]['source'] and
                    (stage=='missing')==(result['source'] is None)==(category is None) and
                    stage in ('missing','terminal','heldout','review'),'Wrong revision')
            expected = None if category in (None,'invalid_submission') else int(category=='pass')
            require(type(result['reward']) is type(expected) and result['reward']==expected,
                    'Category/score mismatch')
        table[trial] = rec,probe
    updated = []
    revisions = []
    for pair in pairs:
        scores = []
        for i,t in enumerate(pair['trials']):
            result,probe = table.pop(t)
            require(probe['side']==i and probe['task']==pair['tasks'][i] and
                    all(pair[k]==probe[k] for k in ('origin','family','round','observer'))
                    and ledger[t]['initial']==pair['initial'],'Wrong starting pair')
            y = result['final']['reward']
            if y!=pair['rewards'][i]:
                revisions.append(dict(trial=t,previous=pair['rewards'][i],current=y,
                                      category=result['final']['category']))
            scores.append(y)
        updated.append(dict(pair,rewards=scores,both=scores==[1,1],
                            both_checked=scores==[1,1] and pair['contrast']==[True,True]))
    require(not table and len(updated)==324,'Incomplete pairing')
    return updated,revisions


def structural(root,version=pin_report.V):
    """A separate five-arm comparison. Preserve membership, including shared trials."""
    pin = 'ebc0b405ed0f764e2b01b5803016ba5f00fac3bd4a5ba4fde672a9dd2089dd29'
    prior = consume.single(consume.authenticated(selection_report.release.DATA/'results/contrasts.jsonl',pin))
    rows = list(consume.rows(root,version.current,phase='V'))
    updated = ladders.report([dict(r,reward=r['current_reward'],category=r['current_category'],
                                   repair=r['current_repair']) for r in rows])
    cohorts = {}
    ids = set()
    for key,old in prior['ladder'].items():
        arm = updated['ladder'][key]
        for a,b in zip(old['cells'],arm['cells'],strict=True):
            require(a['trials']==b['trials'] and a['task']==b['task'],'Ladder membership drift')
            ids.update(t for group in b['trials'].values() for t in group)
        cohorts[key] = dict(previous={k:v['success'] for k,v in old['overall'].items()},
                            current={k:v['success'] for k,v in arm['overall'].items()},
                            starts={k:v['starts'] for k,v in arm['overall'].items()})
    require(len(ids)==updated['unique_ladder']['starts'],'Duplicated arm')
    return dict(pin=pin,cohorts=cohorts,distinct=len(ids))


def summarize(root,checks,version=pin_report.V):
    updated,changes = join(root,checks,version)
    rows = list(zip(checks,selection_report.data('first'),strict=True))
    def before(item):
        probe = item[1]
        return probe['first_action'] is not None and not probe['prior_test']

    def describe(items):
        counts = Counter()
        counts['n'] = len(items)
        for rec,probe in items:
            for k in ('first','final'):
                own = probe[k]['response']=='own'
                win = rec[k]['reward']==1
                counts[k+'_signal'] += own
                counts[k+'_full'] += win
                counts[k+'_signal_only'] += own and not win
                counts[k+'_full_only'] += win and not own
                counts[k+'_missing'] += rec[k]['stage']=='missing'
                counts[k+'_invalid'] += rec[k].get('category')=='invalid_submission'
            first = rec['first']['reward']==1
            last = rec['final']['reward']
            counts['lost_to_failure'] += first and last==0
            counts['lost_to_null'] += first and last is None
            counts['gained'] += not first and last==1
        return dict(counts)

    groups = {}
    for origin in ('design','scaffold'):
        matched = [(a,b) for a,b in zip(rows[::2],rows[1::2],strict=True)
                   if before(a) and before(b) and a[1]['origin']==origin]
        counts = dict(pairs=len(matched))
        for k in ('first','final'):
            counts[k+'_signal'] = sum(a[1][k]['response']==b[1][k]['response']=='own' for a,b in matched)
            counts[k+'_full'] = sum(a[0][k]['reward']==b[0][k]['reward']==1 for a,b in matched)
        groups[origin] = counts
    return dict(root=version.current,observed=first_edit.response.OBSERVED,
                first=selection_report.PINS['first'],changes=changes,
                table=list(original.table(updated)),matched=original.matched(updated),ladder=structural(root,version),
                by_role={k:original.matched([r for r in updated if r['observer']==observer])
                         for k,observer in [('design',False),('monitor',True)]},
                assigned=describe(rows),before_feedback=describe(list(filter(before,rows))),
                paired_before_feedback=groups)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    parser.add_argument('--channels',action='store_true')
    args = parser.parse_args()
    version,review = pin_report.V,pin_report.review
    if args.channels:
        from . import snapshots,channel_release
        version,review = snapshots.CHANNELS,channel_release
    rows = list(recheck(args.root,args.prefix,version,review))
    result = summarize(args.root,rows,version)
    args.out.mkdir()
    pin = freeze(args.out/'checks.jsonl',rows)
    print(freeze(args.out/'summary.jsonl',[dict(result,checks=pin)]))
