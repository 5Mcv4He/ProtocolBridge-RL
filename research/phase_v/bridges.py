"""Independent handshake, phase and retirement checks on bounded bridge slices."""
from task_families.bridge_lifetimes.verify import Grade,design
from .gates import Gate,require


def onset(info,result):
    require(result['index']==(5 if info['control']=='early' else 3),
            'Expected capture failure in setup or withdrawal following unrelated ready')


GATE = Gate(Grade,onset)
audit = GATE.audit
