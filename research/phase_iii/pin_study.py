"""Matched three-arm contrasts of input legality and active-term observations."""
from collections import Counter,defaultdict
from . import witness_study as study
from .exchange import require


def compare(rows):
    groups = defaultdict(dict)
    for row in rows:
        pair = groups[row['condition']]
        require(row['arm'] not in pair,'Repeated arm')
        pair[row['arm']] = row
    require(len(groups)==40 and all(set(g)==set('ALP') for g in groups.values()),'Missing assignment')
    output = {}
    for a,b in ('AL','LP','AP'):
        result = {}
        for field in ('success','valid','repair_opportunity_chain','submitted_untested',
                      'invalid_tests','tokens','seconds'):
            changes = [(z[a]['kind'],z[b][field]-z[a][field]) for z in groups.values()]
            deletion = [sum(d for obj,d in changes if obj!=k)
                        for k in sorted({obj for obj,_ in changes})]
            result[field] = dict(total=round(sum(d for _,d in changes),3),
                                 higher=sum(d>0 for _,d in changes),
                                 lower=sum(d<0 for _,d in changes),
                                 omit_one_object=[round(min(deletion),3),round(max(deletion),3)])
        output[a+b] = result
    return output


def evidence(root):
    rows = list(study.audit(root,True))
    return dict(arms={a:study.study([r for r in rows if r['arm']==a]) for a in 'ALP'},
                paired=compare(rows))


if __name__=='__main__':
    import json
    print(json.dumps(evidence(study.receiver.ROOT/'pin-study'),indent=2))
