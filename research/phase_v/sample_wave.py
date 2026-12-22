"""Pair only matching starts and conditions. Reconstruct every public pass rejected at terminal."""
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest, read, require
from . import clock_review, diagnostic, interruptions, sample_entry, semantics

DATA = sample_entry.DATA/'wave'
PLAN = '880411a00671a277174bd8b957aafc7dd1c515f360fdede055efddc51dcc42a5'


def catalog():
    return {**diagnostic.register(samples=True), **diagnostic.register(common=True)}


def schedule(entries):
    pairs = defaultdict(list)
    for bank,item,slot,_ in entries.values():
        if slot['origin'] in ('shared','draft'):
            pairs[bank.stem,slot['initial']].append((item,slot))
    require(len(pairs)==17 and all(len(x)==2 and len({s['spec'] for _,s in x})==2
                                   for x in pairs.values()), 'Unmatched starters')
    for wave in range(1,4):
        def order(pair):
            return semantics.key('sample-proof',wave,pair)
        for j,(stem,start) in enumerate(sorted(pairs,key=order)):
            group = pairs[stem,start]
            for i,(item,s) in enumerate(sorted(group,key=lambda a:semantics.key('sample-pair',wave,a[0]['config']))):
                yield dict(wave=wave, trial=f'sample-v1-w{wave}-{j*2+i:02d}', pair=start,
                           stem=stem, panel='common' if stem in ('common','status') else 'samples',
                           config=item['config'],parent=item.get('parent_config',item['config']),
                           family=item['family'],role=item['activity'],slot=s)


START_PLAN = 'f28a8b9099a155d229af50427f1f03bbca3f2452c8dd9a87d55645adc1da026f'


def blocks(entries,study=None):
    if study=='starts':
        jobs = list(starts(entries))
        offsets = [0,*range(2,180,10)]
        for begin,end in zip(offsets,[*offsets[1:],180],strict=True):
            yield 'history-'+jobs[begin]['trial'],jobs[begin:end]
        return
    require(study is None,'Unknown panel')
    jobs = list(schedule(entries))
    require(len(jobs)==102 and Counter(j['stem'] for j in jobs)==
            {'sample':36,'screen':18,'common':36,'status':12}, 'Incomplete study')
    offsets = [0,*range(2,102,10)]
    for begin,end in zip(offsets,[*offsets[1:],102],strict=True):
        yield 'history-'+jobs[begin]['trial'], jobs[begin:end]


def witness(entries, slot, text, prefix):
    bank = entries[slot['trial']][0]
    if bank.stem=='host':
        from .host_wave import witness as assertion_witness
        return assertion_witness(entries,slot,text)
    require(bank.stem in ('sample','common','status','stream','capture','collector'),'Unexpected program discrepancy')
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        _,_,g,replay = bank.bind(slot,p/'files',prefix)
        f = p/'target.sv'
        f.write_bytes(text.encode())
        for role,expected in [('public',1),('terminal',0)]:
            grade = g.grade(f,p/role,role)
            require(grade==replay(g,p/role,role,fingerprint(text)) and
                    grade['reward']==expected and grade['source_sha256']==fingerprint(text),
                    'Non-reproducing public discrepancy')
        x = grade['observation']
        require(grade['category']=='transition_mismatch' and x['status']=='counterexample' and
                x['check']=='pins' and x['expected']!=x['actual'],'Missing pin counterexample')
        return dict(trial=slot['trial'],source=fingerprint(text),index=x['index'])


def review(entries,candidates,prefix):
    return clock_review._review(entries,candidates,prefix,witness)


def batch(folder,ref,jobs,seen,entries,prefix):
    path = folder/ref['batch']/'records.jsonl'
    docs = list(read(path))
    bound = {j['trial']:entries[j['config']] for j in jobs}
    pairs = [(entries[j['config']][1],dict(j['slot'],trial=j['trial'])) for j in jobs]
    candidates = []
    for doc,(_,s) in zip(docs,pairs,strict=True):
        require(doc['slot']==s,'Trial drift')
        r = doc['audit']
        if r['reward']==0 and any(t['source_sha256']==r['source'] and t['reward']==1
                                 for t in doc['public'].values()):
            candidates.append((s,doc['submission']))
    with review(bound,candidates,prefix) as gaps:
        rows,cost = interruptions.verify_batch(folder,ref,pairs,seen)
        require(set(gaps)=={r['trial'] for r in rows if r['public_gap']},'Unconfirmed trial')
    require(docs==list(read(path)),'Records changed')
    return [dict(r,wave=j['wave'],stem=j['stem'],parent=j['parent'],gap=gaps.get(j['trial']))
            for r,j in zip(rows,jobs,strict=True)],cost


def sessions(folder,entries,study=None):
    pin,plan = (START_PLAN,starts) if study=="starts" else (PLAN,schedule)
    require(digest(folder/'enrollment.jsonl')==pin and
            list(plan(entries))==list(read(folder/'enrollment.jsonl')), 'Enrollment drift')
    for name,jobs in blocks(entries,study):
        path = folder/'sessions'/name/'records.jsonl'
        for j,doc in zip(jobs,read(path),strict=True):
            require(doc['slot']==dict(j['slot'],trial=j['trial']), 'Unexpected session')
            yield j,doc


def grade(grader,replay,text,filename,role='terminal'):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = root/filename
        src.write_bytes(text.encode())
        result = grader.grade(src,root/'grade',role)
        require(result==replay(grader,root/'grade',role,fingerprint(text))
                and digest(src)==result['source_sha256']==fingerprint(text),'Score drift')
        fields = {k:result[k] for k in ('category','reward','coverage') if k in result}
        return fields


def examine(folder,entries,prefix,study=None):
    """Evaluate every actual edit, even when a later revision updates the same file."""
    index = {(j['stem'],j['pair'],j['slot']['spec']):j for j in (starts if study else schedule)(entries)}
    for job,doc in sessions(folder,entries,study):
        opposite, = (other for (stem,start,spec),other in index.items()
                     if stem==job['stem'] and start==job['pair'] and spec!=job['slot']['spec'])
        bank,item,_,_ = entries[job['config']]
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            _,_,a,ra = bank.bind(job['slot'],path/'active',prefix)
            _,_,b,rb = bank.bind(opposite['slot'],path/'alternate',prefix)
            def check(text):
                here = grade(a,ra,text,item['file'])
                there = grade(b,rb,text,item['file'])
                require(not (here['reward']==there['reward']==1),'One solution accepted on both tasks')
                return dict(source=fingerprint(text),assigned=here,alternate=there)
            edits = []
            for s in doc['trace']:
                if s['executed'] and s['action']['tool']=='edit':
                    result = check(s['action']['content'])
                    require(result['source']==s['observation']['source_sha256'],'Modified edit')
                    edits.append(dict(result,action=s['action_index']))
            final = None
            if doc['audit']['submitted']:
                final = check(doc['submission'])
                require(final['source']==doc['audit']['source'] and
                        all(doc['audit'][k]==final['assigned'][k] for k in ('reward','category')) and
                        (not edits or edits[-1]['source']==final['source']),'Unreproducible terminal')
            yield dict(trial=job['trial'],config=job['config'],other=opposite['config'],edits=edits,final=final)


def starts(entries):
    """Matched role and requirement across start types. State faults expose the rule."""
    groups = defaultdict(list)
    for bank,item,slot,p in entries.values():
        if bank.stem=='sample' and slot['origin']!='shared':
            key = semantics.key('exposure',p.family,p.observer,slot['origin'])
            groups[key].append((item,slot))
    require(len(groups)==30 and all(len(x)==2 for x in groups.values()),'Start count changed')
    for wave in range(1,4):
        for j,key in enumerate(sorted(groups,key=lambda k:semantics.key('sampling',wave,k))):
            group = sorted(groups[key],key=lambda pair:semantics.key('condition',wave,pair[0]['config']))
            require(len({s['initial'] for _,s in group})==(2 if group[0][1]['origin']=='state' else 1),
                    'Unexpected structural cue')
            for i,(item,s) in enumerate(group):
                yield dict(wave=wave,trial=f'hstart-v1-w{wave}-{j*2+i:02d}',pair=key,stem='sample',
                           panel='samples',config=item['config'],parent=item['config'],family=item['family'],
                           role=item['activity'],slot=s)
