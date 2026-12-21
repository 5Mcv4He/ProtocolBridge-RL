"""Check the first pixel of a new frame arriving at the old line boundary."""
from contextlib import contextmanager
from types import SimpleNamespace
from research.phase_ii.audit import fingerprint,require
from research.phase_iv6.coverage import read,digest
from research.phase_ii import audit
from research.phase_iii import exchange
from .property_review import _LOCK
from pathlib import Path
from .channels import v
from .submission_audit import observation,challenge
from .media import Grade,design
from task_families.clocked_services.score import pack

ROOT = Path(__file__).resolve().parents[2]/'experiments/phase-v'
CASES = {
    'media-round2-016':('sum','48d2025fa191790ca5c07d48dbd8f7b722f088f7ccf45f52f75246d5d6db9919',
                        'restart-witness','4fde0903213736b9d656f859be1284d54e5de7ddd17aee3de3ec154f4c29b964'),
    'media-round2-116':('xor','3a3b2dd8c2072883a6b29447638288a10b588414688860b9ab3d5500a4d47d02',
                        'restart-xor-witness','3b363febd13d553f4a024e8852228419fab14f1e37527eb8456cfbc5c9c9e7ba')
}


def evidence(slot,source,prefix=None,replay=False):
    trial = slot['trial']
    require(trial in CASES,'Unreviewed frame')
    mode,sha,file,pin = CASES[trial]
    panel = ROOT/(file+'.jsonl')
    p, = [x for x in design.objects() if x.name==f'display_monitor_restart_{mode}_retry_scoreboard_v1']
    require(fingerprint(source)==sha and digest(panel)==pin
            and slot['task']==p.name and slot['spec']==fingerprint(p.spec())
            and slot['verifier']==v.api.digest(Grade.identity()),'Different checker')
    seq = [(1,0,0,0,0),(0,1,1,0,1)]+[(0,1,0,0,2)]*3+[(0,1,1,0,3)]
    # A restart counts as pixel one, so EOL must be low even at the old fifth position.
    expected = [(0,0,0,0)]*2+[(1,0,0,0)]*4
    require(list(Grade.steps.predict(p,seq))==expected,'Changed event model')
    io = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
    probe = pack(io,[s+o for s,o in zip(seq,expected)],[(0,)]*6,1)
    terminal = Grade.steps.material(p,'terminal')
    fixed = source.replace('expected_bad_line = (eol != (column',
                           'expected_bad_line = sof ? eol : (eol != (column')
    if mode=='xor':
        fixed = source.replace('assign end_line = (column','assign end_line = !fresh && (column')
    cases = [('parent-restart',source,probe,5),('parent-terminal',source,terminal,1278),
             ('parent-public',source,Grade.steps.material(p,'public'),None),
             ('fixed-restart',fixed,probe,None),('fixed-terminal',fixed,terminal,None)]
    for (k,text,m,index),r in zip(cases,read(panel),strict=True):
        result = (dict(status='pass',observations=m[2]) if index is None else
                  dict(status='counterexample',index=index,actual='1',expected='0',check='pins'))
        require(r['source']==fingerprint(text) and r['control']==k and r['task']==p.name
                and r['bench']==fingerprint(m[0]) and r['vectors']==fingerprint(m[1])
                and r['length']==m[2] and r['compile_exit']==r['run_exit']==0 and
                observation(r['opened'])==observation(r)==result,'Wrong timing evidence')
        if replay:
            require(observation(challenge.simulate(prefix,m,text))==result,'Changed witness')
    return dict(trial=trial,source=sha,expected_bad=0,actual_bad=1,panel=pin)


@contextmanager
def review(pairs):
    with _LOCK:
        original = exchange.behavior
        def checked(events,initial,submitted,reward):
            if events and submitted and reward==0:
                for s,t in pairs:
                    if s['initial']!=initial or s['trial'] not in CASES:
                        continue
                    sha = CASES[s['trial']][1]
                    if events[-1].get('version')==sha and fingerprint(t)==sha:
                        require({e['status'] for e in events if e.get('status') in ('PASS','FAIL')
                                 and e['version']==sha}=={'PASS'},'Changed public history')
                        evidence(s,t)
                        return audit.behavior(events,initial,submitted,None)
            return original(events,initial,submitted,reward)
        try:
            exchange.behavior = checked
            yield
        finally:
            exchange.behavior = original
