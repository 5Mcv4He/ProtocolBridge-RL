"""Pin down the first distinguishing row before accepting simulator receipts."""
from task_families.edge_capture.verify import Grade,design,score
from .gates import Gate,require


def onset(info,result):
    uart = info['task'].split('_')[1] in design.RULES['uart']
    first = 40 if uart else (2 if info['control']=='shared' else 3)
    require(result['index']==first,'Unexplained detection')


GATE = Gate(Grade,onset)
audit = GATE.audit
