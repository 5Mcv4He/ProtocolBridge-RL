"""Offline replay of all edits on two rejected sites. No changes to the submitted bytes or old verdicts."""
from hashlib import sha256
from pathlib import Path

from task_families.spmi_scoreboard_v2.profile import isolate, HOME
from task_families.bridge_sites_v1 import pins, sites, gate
from task_families.diagnostics_v3.pool import ROOT, require, sha, read

PLAN = HOME/'newline-plan.json'


def accepts(key,raw):
    return sites.accepts(key,raw) or (not raw.endswith(b'\n') and sites.accepts(key,raw+b'\n'))


def dependencies():
    return dict(pins.dependencies(), **{'research/site_newline_v4.py':sha(__file__)})


def inputs():
    for row in read(HOME/'B/results.json')['rows']:
        if row['outcome']['category']!='invalid_submission':
            continue
        key, = [k for k in ('002','003') if sites.base(k)==row['base_task_id']]
        root = HOME/'B/exchange'/row['trial_id']
        require(sha(root/'manifest.json')==row['manifest_sha256'],'Changed export')
        unique = {}
        for action in row['actions']:
            if action['status']!='EDITED':
                continue
            h = action['sha256']
            f = root/'artifacts'/(h+'.txt')
            require(sha(f)==h==read(root/'manifest.json')['files']['artifacts/'+f.name],'Changed bytes')
            unique.setdefault(h,[]).append(action['index'])
            raw = f.read_bytes()
            require(not sites.accepts(key,raw) and accepts(key,raw),'Ambiguous scope')
        for idx,src in enumerate(sites.choices(key)):
            require(src.endswith(b'\n'),'Missing delimiter')
            sample = src[:-1]
            require(accepts(key,sample) and not accepts(key,sample+b' ') and
                    not accepts(key,sample+b'\ninitial $finish;'),'Scope expansion')
            expected, = {v for _,_,b,v in gate.controls(key) if b==src}
            h = sha256(sample).hexdigest()
            yield key+'-'+str(idx),sample,dict(key=key,expected=expected,h=h,
                    trial=row['trial_id'],actions=unique.pop(h,[]),submitted=h==row['final_sha256'])
        require(not unique,'Unaccounted edits')


def plan(config,selectors):
    rows = {s:r for s,b,r in inputs()}
    require(len(rows)==13 and sum(len(r['actions']) for r in rows.values())==6,'Unexpected sites')
    return dict(sources=dependencies(),config=sha(config),selectors={k:sha(f) for k,f in selectors.items()},
                scope='Offline only. Public pins, all 13 choices without final LF, one build per distinct file. '
                      'No new terminal claim or release. Stop on a different pin outcome.',
                parent=sha(HOME/'B/results.json'),controls=rows,max_builds=len(rows),max_simulations=len(rows),
                window=sha(HOME/'window.json'),model_starts=0)


def execute(config,selectors,work,before=None):
    require(read(PLAN)==plan(config,selectors),'Changed pin probe')
    engine = isolate(pins)
    engine.accepts = accepts
    engine.dependencies = dependencies
    jobs = {}
    for label,raw,spec in inputs():
        folder = work/label
        new = bool(before and not folder.exists())
        if new:
            before()
        key = spec['key']
        verdict = engine.evaluate(key,raw,config,folder,'public',read(selectors[key])['phases'],launch=new)
        require(verdict['source']==spec['h'] and verdict['checked_edges']==100
                and verdict['reward']==spec['expected'],'Unexpected pin result')
        jobs[label] = verdict
    return dict(plan=sha(PLAN),jobs=jobs)
