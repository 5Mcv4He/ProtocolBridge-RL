"""Keep submission, well-formedness, separation and explanation distinct."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import interruptions,research,trace_lint
from .contrast_entry import STUDY,DATA,design,consume,require
from .contrast_long import LONG
from .contrast_fixed import FIXED
from .contrast_order import LAST
from .contrast_gate import bench,simulate,observation,fingerprint,freeze

INDICES = {
    'contrast':'89b2fc3e0b4db7aec2ab5d35c677a9050079ca9d6ba83c9db3b33914657d4894',
    'longtrace':'7a364c07dd015baa50eb35279a0fda75c7042ca8f9a006ae0b3de70568fbf84d',
    'fixedtrace':'bc9cb0dbdea1df5f820b603e86618005b029718dd8aa6a6c2665ab06edfea9ff',
    'lasttrace':'b7ff227e03e7fcced52393d2b3c10cb2d04f4bbbfa2243722fac068f32b90060'
}


def diagnose(job,text):
    """Enumerate every single clear, including where the grader short circuits."""
    try:
        seq,col,values,claim = design.parse(job,text.encode())
    except ValueError as exc:
        return dict(error=str(exc)),[]
    require(job.mode in ('locate','generate'),'Unexpected reduction')
    a,b = job.pair.traces(seq)
    changes = [i for i,(x,y) in enumerate(zip(a,b,strict=True)) if x!=y]
    histories = [seq]
    valid = []
    for i,row in enumerate(seq[1:],1):
        for j,value in enumerate(row[1:],1):
            for k in range(value.bit_length()):
                if value & (1<<k):
                    alt = [list(r) for r in seq]
                    alt[i][j] -= 1<<k
                    histories.append(tuple(map(tuple,alt)))
                    u,v = job.pair.traces(histories[-1])
                    if u==v:
                        valid.append((i,j,k))
    expected = (a[-1][col],b[-1][col])
    facts = dict(supplied=not job.given or job.given==seq,first_last=changes==[len(seq)-1],
                 pin=expected[0]!=expected[1],values=values==expected,
                 neutral=claim in valid,latest=bool(valid) and claim[0]==max(valid)[0])
    return dict(error=None,cycles=len(seq),first=changes[0] if changes else None,
                options=len(valid),facts=facts,solves=all(facts.values())),histories


def collect(prefix=None):
    base = DATA.parent/'development'
    seen = set()
    for bank in (STUDY,LONG,FIXED,LAST):
        short = bank in (FIXED,LAST)
        refs = consume.authenticated(base/(bank.stem+('-3.jsonl' if short else '-4.jsonl')),INDICES[bank.stem])
        tasks = {s['task']:job for _,s,job in bank.catalog()}
        for (name,pairs),ref in zip(research.blocks(bank,3),refs,strict=True):
            require(name==ref['batch'],'Order')
            rows,_ = interruptions.verify_batch(base,ref,pairs,seen)
            docs = consume.read(base/name/'records.jsonl')
            for row,doc in zip(rows,docs,strict=True):
                job = tasks[row['task']]
                text = doc['initial']['stimulus.json']
                for x in doc['trace']:
                    if x['executed'] and x['action']['tool']=='edit':
                        text = x['action']['content']
                result,traces = (reduced if short else diagnose)(job,text)
                submitted = row['submitted']
                if submitted:
                    require(text==doc['submission'] and result.get('solves')==row['reward'],'Grade disagreement')
                    if prefix:
                        with TemporaryDirectory() as tmp:
                            src = Path(tmp)/'stimulus.json'
                            src.write_bytes(text.encode())
                            grade = bank.engine.Grade(job,prefix).evaluate(src,'terminal')
                            require(grade['reward']==row['reward'] and grade['category']==row['category'],
                                    'Regrade mismatch')
                extra = {}
                if short:
                    extra = carried(job,text)
                    edits = [carried(job,x['action']['content']) for x in doc['trace']
                             if x['executed'] and x['action']['tool']=='edit']
                    extra.update(edit_count=len(edits),copied_rows=sum(e['extra_rows'] is True for e in edits))
                if short:
                    extra['lint'] = [trace_lint.check(job.spec(),x['action']['content'].encode())
                                     for x in doc['trace'] if x['executed'] and x['action']['tool']=='edit']
                    job = job.parent
                yield dict(group=bank.stem,trial=row['trial'],wave=int(name.split('-round')[1][0]),task=row['task'],comparison=job.name,
                           family=job.family,activity=job.mode,budget=doc['slot']['limits']['actions'],
                           submitted=submitted,reward=row['reward'],file=fingerprint(text),
                           tokens=row['tokens'],stop=row['stop'],tests=row['tests'],final=result,**extra),job,traces


def jobs(samples):
    groups = defaultdict(list)
    for line,job,traces in samples:
        if line['submitted'] and traces:
            groups[job.family].append((line,job,traces))
    for family,items in sorted(groups.items()):
        pair = items[0][1].pair
        require(all(j.pair==pair for _,j,_ in items),'Different rules')
        traces = [t for _,_,parts in items for t in parts]
        mat,rtl = bench(pair,traces)
        yield dict(task=family,control='submitted',files={r['trial']:r['file'] for r,_,_ in items},
                   fragments=len(traces),length=mat[2],source=fingerprint(rtl),bench=fingerprint(mat[0]),
                   vectors=fingerprint(mat[1]),expect=dict(status='pass',observations=mat[2])),mat,rtl


def reduced(job,text):
    """Do not give credit for dropping an illegal field. Log that counterfactual separately."""
    try:
        expanded = job.expand(text.encode())
    except ValueError as exc:
        return dict(error=str(exc)),[]
    return diagnose(job.parent,expanded)


def carried(job,text):
    import json
    try:
        data = json.loads(text,object_pairs_hook=design.unique)
    except (ValueError,RecursionError):
        return dict(extra_rows=None)
    if type(data) is not dict or 'rows' not in data:
        return dict(extra_rows=False)
    rows = data.pop('rows')
    result,_ = reduced(job,design.compact(data))
    return dict(extra_rows=True,same_rows=rows==list(map(list,job.parent.given)),if_removed=result)


def table(lines):
    rows = list(lines)
    return dict(starts=len(rows),submitted=sum(x['submitted'] for x in rows),
                passed=sum(x['reward']==1 for x in rows),failed=sum(x['reward']==0 for x in rows),
                invalid=sum(x['submitted'] and x['reward'] is None for x in rows),
                incomplete=sum(not x['submitted'] for x in rows),tokens=sum(x['tokens'] for x in rows),
                extra_rows=sum(x.get('extra_rows') is True for x in rows),
                solved_draft=sum(not x['submitted'] and x['final'].get('solves') is True for x in rows))


def report(samples):
    data = [r for r,_,_ in samples]
    cells = {(r['family'],r['wave'],r['group'],r['activity']):r for r in data}
    require(len(cells)==len(data)==54,'Missing or duplicate comparison')
    def transitions(a,b,mode):
        comparisons = [(r,cells[f,w,b,m]) for (f,w,g,m),r in cells.items() if g==a and m==mode]
        require(len(comparisons)==9,'Unmatched starts')
        return {k:dict(Counter(str(i.get(k))+' to '+str(j.get(k)) for i,j in comparisons))
                for k in ('submitted','reward','extra_rows') if k in comparisons[0][0]}
    return dict(total=table(data),groups={name:table(r for r in data if r['group']==name) for name in INDICES},
                by_activity={n+'-'+a:table(r for r in data if (r['group'],r['activity'])==(n,a))
                             for n,a in sorted({(r['group'],r['activity']) for r in data})},
                budget={a:transitions('contrast','longtrace',a) for a in ('locate','generate')},
                order=transitions('fixedtrace','lasttrace','locate'))


def recheck(samples,prefix):
    from .contrast_entry import PINS
    rows = list(consume.authenticated(DATA/'industrial.jsonl',PINS['industrial']))
    for short in (False,True):
        subset = [s for s in samples if ('extra_rows' in s[0])==short]
        group = list(jobs(subset))
        if not group:
            require(short,'Missing primary trials')
            continue
        require(not short,'Unexpected binary result for the read-only waves')
        path,pin = 'submitted.jsonl',SUBMITTED
        receipts = consume.authenticated(DATA/path,pin)
        for (info,mat,rtl),r in zip(group,receipts,strict=True):
            require(info.items()<=r.items() and observation(r)==info['expect'],'Unmatched cross-check')
            if prefix:
                simulate(mat,rtl,prefix)
            rows.append(r)
    from . import contrast_shortcuts as twins
    for (info,mat,rtl),r in zip(twins.jobs(),consume.authenticated(DATA/'changed-vcs.jsonl',twins.PIN),strict=True):
        require(info.items()<=r.items() and observation(r)==info['expect'],'Mismatched additional check')
        if prefix:
            simulate(mat,rtl,prefix)
        rows.append(r)
    return rows


def industry(root,receipts):
    from . import snapshots,industrial
    old = consume.single(consume.authenticated(snapshots.MONITOR.directory/'industry.jsonl',
          '609e7f72daf0d3fe70eec9c8fd235d5bb9374f615f50c0a2877f6aa576e3a1be'))
    updates = consume.single(consume.authenticated(industrial.ROOT/'results/industry-update.jsonl',old['previous']))
    original = consume.single(consume.authenticated(industrial.ROOT/'results/industry.jsonl',updates['original']))
    submitted = {r['trial']:r['source'] for r in consume.rows(root,snapshots.CONTRAST.current,phase='V')
                 if r['submitted']}
    ids = set(old['added']+updates['response_trials']+original['sample']['trials'])
    require(len(ids)==old['trial_bound'] and len({submitted[t] for t in ids})==old['linked_files'],'Prior mismatch')
    events = []
    for r in receipts:
        for t,h in r.get('files',{}).items():
            require(t not in ids and submitted[t]==h,'Unbound or duplicate cross-check')
            ids.add(t)
        for k,name in [('compile','VCS'),('run','simv')]:
            require(r[k+'_exit']==0 and r[k+'_seconds']>0,'Missing measurement')
            events.append(dict(tool=name,seconds=r[k+'_seconds']))
    extra = industrial.tally(events)
    total = dict(old['total'])
    for tool,values in extra.items():
        total[tool] = {k:round(v+total[tool][k],4) for k,v in values.items()}
    return dict(total=total,increment=extra,linked_files=len({submitted[t] for t in ids}),
                submissions=len(submitted),trial_bound=len(ids),root=snapshots.CONTRAST.current)


SUBMITTED = 'e0bd805348bc7bcb41105d77938e8a958fb34bed3e093fc1c5ac3e4495c6f083'


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--root',type=Path)
    opt = parser.parse_args()
    samples = list(collect(opt.prefix))
    receipts = recheck(samples,opt.prefix)
    opt.out.mkdir(parents=True)
    print(freeze(opt.out/'diagnosis.jsonl',[s[0] for s in samples]))
    print(freeze(opt.out/'comparison.jsonl',[report(samples)]))
    if opt.root:
        print(freeze(opt.out/'industry.jsonl',[industry(opt.root,receipts)]))
