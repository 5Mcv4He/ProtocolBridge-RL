"""Check timer expiry, filtered transitions and set/clear collisions."""
from task_families.event_supervision.verify import Grade,design
from .gates import Gate,require
from . import bundle


def onset(info,result):
    collision = 5 if info['task'].startswith('window_watchdog_') else 4
    require(result['index']==(collision if info['control']=='acknowledge' else 2),
            'Unexpected supervisor witness')


GATE = Gate(Grade,onset)


def audit(opened,industrial,prefix=None,replay=False):
    bundle.audit(GATE,opened,industrial,prefix,replay)
