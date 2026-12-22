"""Version-bound audit of a proposed repair. Offline only; never insert its rows into model feedback."""
from .rubric import verdict,version
from .panel import oracle,emulate

def inspect_change(task,candidate,tested,submitted,prior,tools):
    """prior is a set of tested behavior vectors, scoped to a single task and session."""
    n=task['object']
    initial=task['initial']
    assert initial
    status=verdict(task,candidate,tools)
    checked=tested==version(candidate)
    bound=bool(submitted and checked and version(submitted)==tested)
    terminal=verdict(task,submitted,tools)['reward'] if submitted else None
    result=dict(tested=checked,bound=bound,submitted=bool(submitted),terminal=terminal,
                valid=status['executable'],progress=0,accepted=int(bound and terminal==1))
    if not status['executable']:return result
    before=emulate(n,initial)
    after=emulate(n,candidate)
    target=oracle(n,task['index'])
    changed=before!=after
    old={i for i,(a,b)in enumerate(zip(before,target))if a!=b}
    new={i for i,(a,b)in enumerate(zip(after,target))if a!=b}
    assert old and len(old-new)==status['eliminated'] and len(new-old)==status['new_errors']
    fresh=after not in prior
    result.update(reproduced=len(old),old_fixed=len(old-new),regressions=len(new-old),
                  changed=changed,fresh=fresh,first_fixed=min(old)not in new,
                  progress=int(bound and fresh and changed and new<old))
    return result
