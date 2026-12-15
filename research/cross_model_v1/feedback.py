"""Candidate-bound public diagnostics for deletion-only input. Never used in the pilot."""
import json
from hashlib import sha256
from .repair import violation, PARENT
from .episode import read,sha
from task_families.diagnostics_v1 import bank
from task_families.fifo_subset_v1 import scope_v2
from .transport import require
from scripts.exchange_reduction_v1 import deletion_only


def hint(raw,receipt):
    require(receipt.get('evaluation_role')=='public' and receipt.get('goal')=='detect' and
            receipt['source_sha256']==sha256(raw).hexdigest(),'Unmatched public evidence')
    if len(raw)>1024:
        return None
    try:
        rows=json.loads(raw.decode())
    except (ValueError,UnicodeError):
        return None
    if not (isinstance(rows,list) and 1<=len(rows)<=16 and
            all(isinstance(r,list) and len(r)==3 and all(type(n) is int and 0<=n<=255 for n in r)
                and r[0]<=4 for r in rows)):
        return None
    capture=read(PARENT/'workspace/tests.json')
    issue=violation(capture,rows)
    require((issue is None)==deletion_only(capture,rows),'Conflicting order checks')
    result=dict(source_sha256=receipt['source_sha256'],length=len(rows))
    if issue:
        require(receipt['schema']=='fifo-subsequence-scope-v2' and receipt['grader_sha256']==sha(scope_v2.__file__)
                and receipt['category']=='invalid_submission' and receipt['reward'] is None
                and not receipt['verification_complete'],'Unexpected scope verdict')
        return dict(result,first_unmatched_row=issue,rule='Keep capture order and multiplicity.')
    if receipt['category']!='insufficient_detection':
        return None
    require(receipt['schema']=='diagnostic-grade-v1' and receipt['grader_sha256']==sha(bank.__file__)
            and receipt['reward']==0 and receipt['verification_complete'] and
            receipt['compile_exit']==receipt['simulation_exit']==0 and receipt['checked']==6*len(rows)
            and type(receipt['detected']) is int and 0<=receipt['detected']<=4,'Incomplete public trace')
    return dict(result,objective='reduce_length' if receipt['detected']==4 else 'increase_detection')


def audit(folder):
    trace=read(folder/'session/trace.json')
    results=[]
    for e in trace:
        if e['action'].get('tool')!='test' or not e['executed']:
            continue
        d=folder/'session'/('public-%02d'%e['action_index'])
        r=read(d/'result.json')
        require(e['observation']['source_sha256']==r['source_sha256'] and e['observation']['category']==r['category'],
                'Unrelated trace')
        item=hint((d/'candidate.json').read_bytes(),r)
        results.append(dict(action=e['action_index'],public_receipt=sha256((d/'result.json').read_bytes()).hexdigest(),
                            offline_only=item))
    return results
