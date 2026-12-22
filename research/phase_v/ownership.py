"""Exercise specification conflicts before qualifying any stream task."""
from task_families.stream_ownership.verify import Grade,design,score
from .gates import Gate,require


def onset(info,result):
    # Wrong selection first versus lost state after an intervening offer.
    if info['stage'] == 'terminal':
        p = next(p for p in design.objects() if p.name==info['task'])
        if p.family==design.FORK:
            rule = 14 if p.observer and p.mode=='atomic' else 2
            state = {'elastic':3,'fenced':9 if p.observer else 3,'atomic':4}[p.mode]
        else:
            rule = 5 if p.mode=='second' else 1
            state = 3 if p.mode=='first' else 8
        require(result['index']==(state if info['control']=='state' else rule),
                'Unexpected first conflict')


GATE = Gate(Grade,onset)
audit = GATE.audit
