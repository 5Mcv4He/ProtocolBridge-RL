"""Qualify host response collectors at parity and ownership boundaries."""
from task_families.read_collector.verify import Grade,design,score
from .gates import Gate,require


def onset(info,result):
    require(result['index']==(39 if info['control']=='shared' else 45),
            'Expected a parity error or a WAIT duration conflict')


GATE = Gate(Grade,onset)
audit = GATE.audit
