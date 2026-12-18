"""Short procedural reminder with no version selection or automatic submit."""
from . import reduction as red,wave_study
from .exchange import v,require

POLICY = 'sequence_reserve_action_v1'


def allocation():
    n = 0
    for s in red.allocation():
        if not s['arm'].endswith('8'):
            continue
        for j in range(2):
            active = (n//2+n+j)%2
            yield dict(s,trial=f'reserve-{n:02d}-{j}',arm=s['arm'][0]+('+' if active else '-'),
                       feedback=POLICY if active else wave_study.CAUSE)
        n += 1


def attach(s,slot):
    require(slot['feedback']==POLICY and s.limits.tests==8 and s.max_actions==20,
            'Different budget')
    wave_study.attach(s,dict(slot,feedback=wave_study.CAUSE))
    previous = s.handle

    def handle(action):
        obs = previous(action)
        left = s.max_actions-s.actions
        if not s.done and 1<=left<=4:
            require(obs is s.trace[-1]['observation'],'Unattached reminder')
            obs['delivery_reminder'] = dict(actions_left=left,
                message='Reserve one action for explicit submit. A test or text response does not submit.')
            v.save(s.out/'trace.json',s.trace)
        return obs
    s.handle = handle
