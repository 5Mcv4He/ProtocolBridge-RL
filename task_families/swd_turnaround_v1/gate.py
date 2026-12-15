"""Qualify the SWD direction-change assertion separately from the host capture."""
from hashlib import sha256
from pathlib import Path

from . import challenge, property as prop
from .property import GOAL, HOME, ROOT, capture, read, require, sha

PLAN = HOME/'swd-assertion-plan.json'
PROOF = HOME/'swd-assertion.json'
GOOD = b'(park || last) |=> !oe;'
OTHER = b'(last != park) |=> (oe == 1\'b0);'
START = b'park |=> !oe;'


def controls():
    for role in ('public','terminal','heldout'):
        yield role, role, GOOD, 1
    yield 'alternate','terminal',OTHER,1
    yield 'miss_return','public',START,0
    yield 'miss_request','terminal',b'last |=> !oe;',0
    for label,body in [('same_edge',b'|-> !oe'), ('pulled_up',b'|=> line_bit'),
                       ('reject_all',b"|=> 1'b0"), ('accept_all',b"|=> 1'b1")]:
        yield label,'terminal',b'(park || last) '+body,0
    yield 'silent','terminal',b"(park && last) |=> !oe",0
    yield 'empty','public',b'',None
    yield 'extra','terminal',GOOD+b' $finish;',None


def design(selector_hash):
    frozen = read(capture.PLAN)
    require(all(sha(ROOT/n)==v for n,v in frozen['sources'].items())
            and sha(capture.PLAN)==read(capture.PROOF)['plan'],'Capture dependencies')
    deps = {**frozen['sources'],**prop.sources()}
    for p in [capture.PLAN,*Path(__file__).resolve().parent.glob('*.py'),
              ROOT/'environment/native_tools/mechanism_audit_v1.py']:
        deps[str(p.relative_to(ROOT))] = sha(p)
    jobs = [dict(label=k,role=r,source=sha256(b).hexdigest(),reward=v) for k,r,b,v in controls()]
    return dict(sources=deps,selector=selector_hash,config=frozen['transport'],window=frozen['window'],
                controls=jobs,builds=11,sdk_builds=4,model_starts=0,
                scope='SWD target output enable one sample after either marker. Disjoint read rows '
                      'from one public host campaign. Corruptions and independent logic challenges '
                      'are synthetic at the assertion input. No unseen-protocol claim.')


def check_job(row,role,raw,reward):
    require(row['goal']==GOAL and row['source_sha256']==sha256(raw).hexdigest()
            and row['evaluation_role']==role and row['reward']==reward
            and row['verification_complete']==(reward is not None),'Changed control')
    if reward is None:
        require('capture' not in row and row['category']=='invalid_submission','Invalid property ran')
        return
    require(row['vcs']==read(capture.PROOF)['vcs'] and row['compile_exit']==row['simulation_exit']==0
            and row['checked']==2722 and row['required_hits']==192 and row['required_failures']==80
            and len(row['evidence_sha256'])==64,'Incomplete assertion run')
    if reward:
        require(row['category']=='pass' and row['actual_hits']==192
                and row['missed']==row['false_alarms']==0,'Bad pass')
    else:
        require(row['category'] in ('missing_activity','transition_mismatch')
                and row['missed']+row['false_alarms']>0,'No rejection witness')


def qualify(record):
    plan = read(PLAN)
    require(record['plan']==sha(PLAN) and plan==design(plan['selector']),'Changed verification path')
    jobs = record['jobs']
    require(set(jobs)=={k for k,*_ in controls()},'Missing control')
    captures = {k:jobs[k]['capture'] for k in ('public','terminal','heldout')}
    require(len(set(captures.values()))==3 and set(record['logic'])==set(captures),'Capture reuse')
    for r in record['logic'].values():
        require(r['triggers']==r['next_clock_on_gaps']==1 and r['same_clock']==0
                and r['function_pairs']==7688,'Incomplete ambiguity check')
    for k,role,raw,reward in controls():
        row = jobs[k]
        check_job(row,role,raw,reward)
        if reward is not None:
            require(row['capture']==captures[role],'Wrong partition')
    require(len({j['evidence_sha256'] for j in jobs.values() if j['verification_complete']})==plan['builds']
            and jobs['silent']['actual_hits']==0 and jobs['accept_all']['missed']==80
            and jobs['reject_all']['false_alarms']>0,'Weak challenge')


def execute(config,folder,selector,out,before=None):
    plan = read(PLAN)
    require(plan==design(sha(selector)) and sha(config)==plan['config'],'Changed plan')
    g = prop.Grader(config,folder,selector)
    result = dict(plan=sha(PLAN),logic={k:challenge.audit(v['frames']) for k,v in g.bank.items()},jobs={})
    for label,role,raw,reward in controls():
        path = out/label
        if before and not path.exists():
            before()
            out.mkdir(exist_ok=True)
            src = path.with_suffix('.sv')
            with src.open('xb') as stream:
                stream.write(raw)
            g.grade(src,path,role)
        row = prop.replay(g,path,role,sha256(raw).hexdigest())
        check_job(row,role,raw,reward)
        result['jobs'][label] = row
    qualify(result)
    return result
