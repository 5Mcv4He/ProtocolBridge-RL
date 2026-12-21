"""Check frame collisions and integrity independently, including compound faults."""
from task_families.frame_commit.verify import Grade,design
from .gates import Gate,require
from . import bundle


def onset(info,result):
    width = 3 if info['task'].startswith('spmi_') else 4
    k = info['control']
    require(result['index']==width*(3 if k=='integrity' else 2),'Unexpected frame witness')


GATE = Gate(Grade,onset)


def audit(opened,industrial,prefix=None,replay=False):
    bundle.audit(GATE,opened,industrial,prefix,replay)
