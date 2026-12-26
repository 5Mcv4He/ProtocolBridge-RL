"""Distinguish obeying a pin rule from copying, toggling or reversing the rule."""
from collections import Counter,defaultdict
from functools import lru_cache
from . import holdpins,aliases,wiring
from research.phase_vi.assets import pin,require


@lru_cache(None)
def traces(obj,low):
    return tuple((seed,pin(str(list(holdpins.oracle(obj,holdpins.stimulus(seed),low)))))
                 for seed in (8361,72))


def output(g,obj,board):
    """Return the effective level or None if neither contract is met."""
    if board:
        if 'errors' not in g:
            return None
        require(set(g['errors'])=={'heldout','repeat','terminal'},'Missing grid')
        matches=[level for level in (0,1) if all(errors[level]==0 for errors in g['errors'].values())]
    else:
        if g['category'] not in ('pass','mismatch'):
            return None
        signature=tuple((entry['seed'],entry['trace']) for entry in g['checks'])
        matches=[level for level in (0,1) if traces(obj,level)==signature]
    require(len(matches)<=1,'Indistinguishable pin levels')
    return matches[0] if matches else None


def classify(start,results):
    require(len(results)==2 and start in (0,1),'Incomplete contrast')
    if None in results:
        return 'unresolved_pair'
    if results[0]!=results[1]:
        return 'rule' if results[0]==0 else 'reversed'
    return 'same_as_input' if results[0]==start else 'always_change'


def report(name,runs):
    board=name in ('wiring','transferpin')
    tasks=(wiring.dataset()[1] if board else aliases.data() if name=='aliases' else holdpins.data())['test']
    result={}
    for r in runs:
        groups=defaultdict(dict)
        for t,g in zip(tasks,r['grade']['rows'],strict=True):
            require(t['id']==g['id'],'Candidate drift')
            obj=t['object']
            seen=output(g,obj,board)
            require((seen==t['desired'])==g['passed'],'Classification mismatch')
            view=t['id'].split('/')[0] if name=='aliases' else 'original'
            groups[view,obj,t['start'],t.get('inv',0)][t['desired']]=seen
        details=defaultdict(Counter)
        matched=defaultdict(dict)
        for (view,obj,start,inverted),v in groups.items():
            key=view+('/negative' if inverted else '/direct')
            outcome=classify(start,v)
            details[key][outcome]+=1
            details[key]['pairs']+=1
            matched[view,obj,start][inverted]=outcome
        if not board:
            for (view,obj,start),styles in matched.items():
                b=details[view+'/conventions']
                b.update(n=1,robust=styles[0]==styles[1]=='rule',
                         positive_shortcut=styles[0]=='rule' and styles[1]=='reversed')
        result[r['run']]=dict(details)
    return result
