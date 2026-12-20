"""Outcome-blind cross-stage enrollment and a common engineering entry point."""
import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iii import suite as early, observe
from research.phase_iv import suite as middle, bench
from research.phase_iv5 import suite as recent
from .coverage import ROOT, digest, read, freeze, require


# Quotas are for enrolled conditions. No claim of independence across these families.
QUOTAS = {
    'pin-study': ('defect_detection',),
    'keep-study': ('regression_repair',),
    'scope-study': ('policy_repair',)*2,
    'join-study': ('policy_repair',)*2,
    'pin-budget': ('pattern_design','pattern_repair'),
    'burst-scope': ('module_design','module_repair'),
    'scan-budget': ('module_design','module_repair'),
    'pixel-revised': ('module_design','module_repair'),
    'page-revised': ('module_design','module_repair'),
    'stereo-budget': ('control_repair',)*2,
    'controller': ('implementation','completion','single_repair','multi_repair'),
    'patterns': ('detect','isolate','minimum'),
    'timing': ('timing_constraints','constraint_debug')
}
TRACK = dict(controller='width',patterns='diagnosis',timing='timing')
QUICK = {('pin-study','defect_detection'),('scope-study','policy_repair'),
         ('scan-budget','module_repair'),('stereo-budget','control_repair'),
         ('controller','implementation'),('patterns','isolate'),('timing','constraint_debug')}


@lru_cache(None)
def slots(profile):
    if profile in TRACK:
        return {s['trial']:s for s in recent.slots(TRACK[profile])}
    if profile in early.PROFILES:
        return early.inventory(profile)
    require(profile in middle.CURRENT,'Historical-only scorer')
    return middle.index(profile)


def selection(history):
    require(digest(history)==json.loads((ROOT/'intake.json').read_text())['history'],'Wrong planning frame')
    rows = list(read(history))
    require(digest(ROOT/'original.jsonl')==json.loads((ROOT/'intake.json').read_text())['files']['original'],
            'Changed original reference list')
    original = {r['config']:r['prior'] for r in read(ROOT/'original.jsonl')}
    reserved = {r['task'] for r in rows if r.get('study_role')=='reserved'}
    seen, quick, used = set(),set(),set()
    for cohort,activities in QUOTAS.items():
        source = slots(cohort)
        def identifier(r):
            return original.get(r.get('config')) if cohort in middle.CURRENT else r['trial']
        eligible = [r for r in rows if r['cohort']==cohort and identifier(r) in source and
                    r['status'] in ('open-study','current','followup') and r['task'] not in reserved
                    and r['runtime']=='direct' and r['feedback']=='category'
                    and r['limits']['tests']==(4 if cohort in early.PROFILES else 2)]
        for activity in activities:
            pool = [r for r in eligible if r['activity']==activity and r['config'] not in seen]
            require(pool,f'No comparable qualified {cohort} {activity} in {len(eligible)} eligible slots')
            def rank(r):
                return (r['task'] in used,sha256(('iv6-std/'+r['config']).encode()).digest(),r['trial'])
            r = min(pool,key=rank)
            s = source[identifier(r)]
            require(all(r[k]==s[k] for k in ('task','spec','initial','feedback','limits','verifier')),
                    'Historical entry drift')
            seen.add(r['config'])
            used.add(r['task'])
            pair = cohort,activity
            fast = pair in QUICK and pair not in quick
            quick.add(pair)
            meta = {k:r.get(k) for k in ('phase','activity','role','family','capability','complexity',
                    'joint','base','file','config','engineering_object','origin','runtime')}
            yield dict(meta,profile=cohort,slot=s,anchor=r['trial'],quick=fast,standard_repeats=5,key=f'pb{len(seen):02d}')
    require(QUICK<=quick,'Incomplete quick enrollment')


def bind(item,destination,prefix=None):
    profile = item['profile']
    s = item['slot']
    key = s['trial']
    require(profile in QUOTAS and slots(profile)[key]==s,'Unknown task or slot drift')
    if profile in TRACK:
        actual,bound = recent.bind(TRACK[profile],key,destination,prefix)
    elif profile in early.PROFILES:
        actual,*bound = early.bind(profile,key,destination,prefix)
    else:
        actual = middle.index(profile)[key]
        bound = middle.materialize(profile,key,destination,prefix)
    m,files,g,replay = bound
    require(actual==s and m['task_id']==s['task'] and set(files)=={'spec.md',item['file']}
            and item['file']==m['deliverable'] and digest(files[item['file']])==s['initial']
            and digest(files['spec.md'])==s['spec'],'Changed public input')
    return m,files,g,replay


def driver(item):
    return bench if item['profile']=='burst-scope' else observe


def evaluate(item,src,out,prefix=None):
    require(src.is_file() and not out.exists(),'Use a candidate and fresh output')
    with TemporaryDirectory() as tmp:
        m,_,judge,replay = bind(item,Path(tmp)/'work',prefix)
        before = digest(src)
        out.mkdir(parents=True)
        verdict = judge.grade(src,out/'terminal','terminal')
        require(verdict==replay(judge,out/'terminal','terminal',before) and digest(src)==before,
                'Unstable artifact or inconsistent evidence')
        return dict(key=item['key'],source=before,reward=verdict['reward'],category=verdict['category'])


PIN = 'd2cc63fd5eed6104a4afb381091387032eea063114240df3450613ea73db6e40'


def roster(quick=False):
    path = ROOT/'standard.jsonl'
    require(digest(path)==PIN,'Standard enrollment changed')
    return [x for x in read(path) if x['quick'] or not quick]


def schedule(items):
    """Repeat blocks alternate the order of tasks. Quick is a projection, never counted twice."""
    for n in range(5):
        for x in sorted(items,key=lambda i:sha256(f"iv6/{n}/{i['key']}".encode()).digest()):
            require(x['standard_repeats']==5,'Enrollment drift')
            yield x,dict(x['slot'],trial=f"standard-{n+1}-{x['key']}")


def export(item,out,prefix=None):
    with TemporaryDirectory() as work:
        _,files,_,_ = bind(item,Path(work)/'generated',prefix)
        out.mkdir(parents=True,exist_ok=False)
        for name,path in files.items():
            with (out/name).open('xb') as dst:
                dst.write(path.read_bytes())


def interact(item,out,send,prefix=None):
    """Trusted operator entry. Only the requests passed to send are model-visible."""
    import time
    from research.phase_iii.exchange import v
    require(item in roster(),'Unenrolled trial')
    out.mkdir(parents=True,exist_ok=False)
    m,files,g,replay = bind(item,out/'input',prefix)
    slot = item['slot']

    def callback(i,body,timeout):
        p = out/f'api-{i:02d}.json'
        with p.open('x') as f:
            json.dump(dict(request=body,started=time.time()),f)
        reply = send(i,body,timeout)
        with p.with_suffix('.response.json').open('x') as f:
            json.dump(dict(response=reply,ended=time.time()),f)
        return reply

    def grade(src,path,role):
        before = digest(src)
        t0 = time.monotonic()
        result = g.grade(src,path,role)
        with (out/('time-'+path.name+'.json')).open('x') as f:
            json.dump(dict(role=role,seconds=time.monotonic()-t0),f)
        require(digest(src)==before and replay(g,path,role,before)==result,'Unstable check')
        return result

    v.save(out/'plan.json',dict(slot=slot,enrollment=PIN))
    driver(item).run(out,m,files,grade,slot,callback)
    stop = v.read(out/'stop.json')
    result = v.read(out/'terminal.json')
    require(stop['submitted'] or result['reward'] is None,'Unsubmitted score')
    if stop['submitted']:
        require(result['source_sha256']==digest(out/'session/submission'/item['file']),
                'Final byte mismatch')
    return dict(key=item['key'],submitted=stop['submitted'],stop=stop['reason'],
                reward=result['reward'],category=result['category'])


def compatible(item,row):
    # Old intervention arms can share a configuration fingerprint with the basic arm.
    # A matching label does not establish equal provider weights across release dates.
    s = item['slot']
    return (row.get('config')==item['config'] and row.get('family')==item['family'] and
            row.get('provider')=='deepseek' and row.get('model')=='deepseek-flash' and
            row.get('runtime')==item['runtime'] and row.get('file')==item['file'] and
            all(row.get(k)==s[k] for k in ('task','limits','initial','spec','verifier','feedback')))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command',choices=('list','start','evaluate','rebuild','history'))
    cli.add_argument('--key')
    cli.add_argument('--quick',action='store_true')
    cli.add_argument('--out',type=Path)
    cli.add_argument('--src',type=Path)
    cli.add_argument('--history',type=Path)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--filter',help='Substring of role, family, activity or capability')
    a = cli.parse_args()
    items = [x for x in roster(a.quick) if a.key in (None,x['key']) and
             (not a.filter or any(a.filter.casefold() in str(x[k]).casefold()
                                  for k in ('family','role','activity','capability')))]
    if a.command=='list':
        for x in items:
            print(json.dumps(x))
    elif a.command in ('start','evaluate'):
        require(len(items)==1 and a.out,'Choose a single task and an unused location')
        if a.command=='start':
            export(items[0],a.out,a.prefix)
        else:
            require(a.src,'Need candidate path')
            print(json.dumps(evaluate(items[0],a.src,a.out,a.prefix)))
    else:
        require(a.history and digest(a.history)==json.loads((ROOT/'intake.json').read_text())['history'],
                'Supply the frozen historical ledger')
        if a.command=='rebuild':
            require(list(selection(a.history))==roster(),'Rebuilt enrollment differs')
            print(PIN)
            return
        from research.phase_iv5.report import counts
        rows = list(read(a.history))
        for x in items:
            matches = [r for r in rows if r.get('config')==x['config']]
            group = [r for r in matches if compatible(x,r)]
            require(any(r['trial']==x['anchor'] for r in group),'No enrollment evidence')
            print(json.dumps(dict(key=x['key'],historical=counts(group),
                                  excluded=[r['trial'] for r in matches if r not in group],trials=[r['trial'] for r in group])))


if __name__=='__main__':
    main()
