"""Cross-check a stratified set of raw submissions. Proprietary executors stay external."""
from collections import Counter
from research.phase_vi.assets import pin, require
from research.phase_vii.generalization import handoff as h, handoff_grade as grade
from research.phase_vii.generalization import pins, whole, handoff_bounded as sat
from . import tasks, study, challenge


def responses(by_name, held_only):
    for name, r in by_name.items():
        block = name.split('-')[0]
        info = study.STUDIES[block]
        if info.panel == 'dev' and held_only:
            continue
        for t, y, s in zip(tasks.cases(info.panel), r['result']['rows'], r['grade']['rows'], strict=True):
            if s['category'] not in ('pass', 'mismatch'):
                continue
            text = grade.revision(t, grade.unwrap(y['text']), info.mode)
            require(pin(text) == s['candidate'], 'Changed module')
            yield info, t, name, s, text


def stratified(by_name):
    def candidates():
        for info, t, name, s, text in responses(by_name, True):
            src = whole.ports.strip_comments(text)
            label = ('full' if info.mode == 'full' else 'edit') + ('-pass' if s['passed'] else '-fail')
            priority = (not t['mask'], s['copy'], -t['mask'].bit_count(), s['candidate'], name, t['id'])
            yield priority, t['obj'], label, name, info.panel, s, src
    chosen, seen = set(), set()
    for _, obj, label, name, panel, score, src in sorted(candidates()):
        if (obj, label) in chosen or pin(src) in seen:
            continue
        chosen.add((obj, label))
        seen.add(pin(src))
        yield obj, label, name, panel, score, src


def sample(by_name):
    for obj, label, name, panel, score, src in stratified(by_name):
        api = tasks.source(panel)
        seq = [x for seed in api._SEEDS for x in api._stimulus(obj, seed)]
        tb = pins.BENCH.replace('N', str(len(seq))).replace('module tb;', 'module monitor;')
        tb = tb.replace('"vec.hex"', '"input.mem"').replace('Y %b', 'READ %b')
        mem = ''.join(f'{r*65536+d:05x}\n' for r, d in seq)
        values = pins.simulate(src, seq)[0]
        version = int(score['id'].split('/')[1])
        truth = [v for seed in api._SEEDS for v in api._truth(obj, version, seed)]
        errors = sum(a != b for a, b in zip(values, truth, strict=True))
        require(errors == score['errors'], 'Independent replay drift')
        yield dict(object=obj, label=label, response=score['candidate'], source=pin(src),
                   id=score['id'], run=name, vectors=pin(mem), bench=pin(tb), edges=len(seq),
                   errors=errors, open=pin(str([format(v, '016b') for v in values]))), src, tb, mem


def audit(by_name, vcs, simulate):
    require(vcs and len(set(r['source'] for r in vcs)) == len(vcs), 'Repeated industrial sample')
    for (obj, label, name, panel, score, src), r in zip(stratified(by_name), vcs, strict=True):
        require((r['object'],r['label'],r['run'],r['source'],r['response'],r['id']) ==
                (obj,label,name,pin(src),score['candidate'],score['id']), 'Unlinked industrial check')
    if simulate:
        for (meta, *_), row in zip(sample(by_name), vcs, strict=True):
            require(all(row[k] == v for k, v in meta.items()), 'Different industrial sample')
    candidates = [s['candidate'] for _,_,_,s,_ in responses(by_name, True)]
    return dict(roles=Counter(x['label'] for x in vcs), files=len(vcs),
                measured=len(candidates), distinct=len(set(candidates)),
                objects=Counter(x['object'] for x in vcs), clocks=sum(x['edges'] for x in vcs),
                agree=sum(r['industrial'] == r['open'] for r in vcs),
                build_s=round(sum(r['build_s'] for r in vcs), 4),
                simulation_s=round(sum(r['simulation_s'] for r in vcs), 4))


def distinct_passes(by_name):
    """Collapse repeated modules only within a single functional contract."""
    files = {}
    for info, t, name, s, text in responses(by_name, False):
        if s['strict']:
            key = (info.panel, t['obj'], t['version'], s['candidate'])
            if key not in files:
                files[key] = (t,text,[])
            files[key][2].append([name,s['id']])
    for key, (t,text,uses) in sorted(files.items()):
        yield dict(panel=key[0], obj=key[1], version=key[2], candidate=key[3], uses=uses),t,text


def controls():
    for panel in ('reserve','exotic'):
        for t in tasks.cases(panel):
            if t['reverse'] == 0 and t['mask'] in (0,3):
                yield dict(panel=panel, obj=t['obj'], version=t['version'], candidate=pin(t['draft']),
                           role='negative' if t['mask'] else 'positive'), t, t['draft']


def bounded(meta, t, text):
    # Independent event score elsewhere. Here change the syntactic encoding of both rules.
    lines = [f'assign {n} = (({s} && ({a})) || (!{s} && ({b})));'
             for n,(s,a,b) in zip(t['names'], t['rules'], strict=True)]
    ref = h.merge(t['good'], t['names'], lines)
    return dict(meta, reference=pin(ref), depth=sat.DEPTH, **sat.compare(ref, text))


def evidence(by_name):
    for args in controls():
        yield bounded(*args)
    for meta,t,text in distinct_passes(by_name):
        record = dict(meta, role='model', check=challenge.confirm(meta['panel'],t,text))
        yield record if meta['panel']=='dev' else bounded(record,t,text)


def review(by_name, rows, simulate=False):
    if simulate:
        for row, rerun in zip(rows, evidence(by_name), strict=True):
            require(all(row[k] == v for k,v in rerun.items() if k not in ('seconds','log')),
                    'Different independent check')
    models = [r for r in rows if r['role']=='model']
    for (meta,t,text), r in zip(distinct_passes(by_name), models, strict=True):
        require(all(r[k]==v for k,v in meta.items()) and r['check']['candidate']==pin(text),
                'Unlinked independent check')
    for (meta,t,text),r in zip(controls(), (r for r in rows if r['role']!='model'), strict=True):
        require(all(r[k]==v for k,v in meta.items()), 'Control drift')
    return dict(distinct=len(models), uses=sum(len(r['uses']) for r in models),
                supplementary=Counter(r['check']['status'] for r in models), depth=sat.DEPTH,
                bounded=Counter(r['role']+'/'+r['outcome'] for r in rows if 'outcome' in r),
                seconds=round(sum(r.get('seconds',0) for r in rows),3))


def field_sample(jobs):
    """Prioritize actual repairs and regressions on twelve legacy interfaces."""
    from . import field
    from research.phase_vii.generalization import systems, probes as scope
    choices = {}
    for job in jobs:
        for t,a,r in zip(field._cases(),job['result']['rows'],job['grade']['rows'],strict=True):
            if t['panel'] != 'historical' or 'scores' not in r:
                continue
            success, damaged = r['passed'], t['role']=='bad'
            key = t['obj'], 'pass' if success else 'fail'
            priority = (success != damaged, r['copy'], not r['scope'], r['candidate'], job['run'], t['id'])
            if key not in choices or priority < choices[key][0]:
                choices[key] = priority, t, a, r
    for _,c,grader,legal in systems.targets():
        for label in ('pass','fail'):
            key = c.family,label
            if key not in choices:
                continue
            priority,t,a,r = choices[key]
            src = grade.revision(t,grade.unwrap(a['text']),'context')
            require(pin(src)==r['candidate'],'Candidate changed')
            role = 'heldout' if label=='pass' or not r['scores'][1] else 'terminal'
            packed = grader.steps.material(c,role)[1].splitlines()
            expected,_ = scope.observe(c,c.source(legal[1]),packed)
            require(all(row.endswith(v) for row,v in zip(packed,expected,strict=True)),
                    'Independent legal implementation disagrees')
            observed,_ = scope.observe(c,src,packed)
            errors = sum(a!=b for a,b in zip(observed,expected,strict=True))
            require((errors==0)==r['passed'], 'Field timing or oracle drift')
            tb,vec = scope.bench(c,packed)
            tb = tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
            yield dict(object=c.family,label=label,run=priority[-2],id=t['id'],role=role,
                       initial=t['role'],response=pin(src),source=pin(src),vectors=pin(vec),
                       bench=pin(tb),edges=len(packed),errors=errors,open=pin(str(observed)),
                       expected=pin(str(expected))),src,tb,vec


def field_review(jobs, vcs, simulate):
    require(vcs and len({r['source'] for r in vcs}) == len(vcs), 'Repeated field check')
    index = {(j['run'],r['id']):r for j in jobs for r in j['grade']['rows'] if 'scores' in r}
    for r in vcs:
        parent = index[r['run'],r['id']]
        require(r['source']==parent['candidate'] and parent['passed']==(r['open']==r['expected']),
                'Wrong industrial link')
    if simulate:
        for (meta,*_), r in zip(field_sample(jobs), vcs, strict=True):
            require(all(r[k]==v for k,v in meta.items()),'Field audit drift')
    return dict(files=len(vcs),measured=len(index),
                distinct=len({r['candidate'] for r in index.values()}),
                objects=len({x['object'] for x in vcs}),clocks=sum(x['edges'] for x in vcs),
                statuses=Counter(x['initial']+'-to-'+x['label'] for x in vcs),
                agree=sum(r['industrial']==r['open'] for r in vcs),
                build_s=round(sum(r['build_s'] for r in vcs),4),
                simulation_s=round(sum(r['simulation_s'] for r in vcs),4))
