"""Check that each return is attributed to a live request."""
from task_families.response_slots.verify import Grade,design
from .gates import Gate,require
from . import bundle


def onset(info,result):
    if info['task'].startswith(design.READ+'_'):
        first = 5 if info['control']=='capacity' else 2
    else:
        first = 4 if info['control']=='identity' else 3
    require(result['index']==first,'Wrong failure phase')


GATE = Gate(Grade,onset)


def audit(opened,industrial,prefix=None,replay=False):
    bundle.audit(GATE,opened,industrial,prefix,replay)
