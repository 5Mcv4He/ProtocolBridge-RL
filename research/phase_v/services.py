"""A transmitter with a pending slot and a controller with deferred commits."""
from task_families.clocked_services.verify import Grade, design
from .gates import Gate, require


def onset(info,result):
    task = info['task']
    if task.startswith(design.UART+'_'):
        indices = dict(capture=5,release=4,compound=6)
    else:
        indices = dict(capture=5 if '_posted_' in task else 4,release=2,compound=2)
    require(result['index']==indices[info['control']],'Unexpected fault mechanism')


GATE = Gate(Grade,onset)
audit = GATE.audit
