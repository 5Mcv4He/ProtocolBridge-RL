"""Controlled public observations. No mutation table, reference file or hidden result."""
from collections import deque
import json
from research.phase_ii import intervention as v, trim
from research.phase_ii.audit import require

POLICIES=('category','location','state')


def alarm(rows, depth):
    queue=deque()
    for index,(op,put,take) in enumerate(rows,1):
        if op==4:
            queue.clear()
            continue
        if op in (2,3):
            if not queue or queue[0]!=take:
                return index,len(queue),'empty' if not queue else 'retired_id'
            queue.popleft()
        if op in (1,3):
            if len(queue)==depth:
                return index,len(queue),'overflow'
            queue.append(put)
    return None


def explain(session, policy):
    require(policy in POLICIES and session.actions==0,'Unknown policy or late registration')
    if policy=='category':
        return
    require(session.task['task_id']==trim.TASK and session.filename=='tests.json','Wrong contract')
    base=session.handle

    def handle(action):
        result=base(action)
        if result.get('status')=='FAIL' and result.get('category')=='insufficient_detection':
            f=session.work/session.filename
            require(action=={'tool':'test'} and v.sha(f)==result['source_sha256']
                    and result is session.trace[-1]['observation'],'Unbound feedback')
            found=alarm(json.loads(f.read_bytes()),5)
            info={'first_illegal_row_1_based':found[0] if found else None}
            if policy=='state' and found:
                info.update(occupancy_before=found[1],violation=found[2])
            result['public_legality']=info
            v.save(session.out/'trace.json',session.trace)
        return result
    session.handle=handle
