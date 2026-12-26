"""Compare use of a supplied measurement before and after optional public testing."""
from collections import Counter, defaultdict
import json
import re
from .archive import load
from .assessment import restore
from research.phase_vi.assets import require

ARMS=('echo_head','echo_tail','decimal_head','decimal_tail')


def classify(text, truth):
    if text is None:
        return 'absent'
    word,a,b = truth
    try:
        w,x,y = json.loads(text)
    except (ValueError,TypeError):
        return 'unparsed'
    if not isinstance(w,list) or not all(type(i)==int for i in [*w,x,y]):
        return 'unparsed'
    if w != word:
        return 'different_word'
    if (x,y)==(a,b):
        return 'exact'
    if (x,y)==(b,a):
        return 'swapped'
    return 'other_values'


def uptake():
    gates = {r['trial']:r for r in load('gates')}
    counts = defaultdict(Counter)
    by_case = defaultdict(dict)
    for doc in load('agents'):
        name = doc['slot']['arm']
        if name not in ARMS:
            continue
        trial = doc['slot']['trial']
        r = gates[trial]
        job = restore(r)
        key = r['gate']['base']
        w,b,a = re.search(r'word is (\[[0-3, ]+\]).*?B \(decimal\): (\d+)\nA \(decimal\): (\d+)',
                          job.report,flags=re.S).groups()
        truth = [json.loads(w),int(a),int(b)]
        require(a!=b and name not in by_case[key],'Ambiguous echo')
        by_case[key][name] = job
        events = [t for t in doc['trace'] if t['executed']]
        delivery = next(i for i,t in enumerate(events) if t['action']['tool']=='read' and
                        t['observation_delivered'] and t['observation'].get('content')==job.spec())
        edits = [i for i,t in enumerate(events) if t['action']['tool']=='edit']
        tests = [i for i,t in enumerate(events) if t['action']['tool']=='test']
        first = events[edits[0]]['action']['content'] if edits else None
        z = counts[name]
        z['n'] += 1
        z['read_before_first_edit'] += int(bool(edits) and delivery<edits[0])
        z['first_edit_before_test'] += int(bool(edits) and (not tests or edits[0]<tests[0]))
        z['first_'+classify(first,truth)] += 1
        final = classify(doc.get('submission'),truth)
        z['final_'+final] += 1
        z['exact_and_passed'] += int(final=='exact' and doc['audit']['reward']==1)
        z['passed_with_other_answer'] += int(final!='exact' and doc['audit']['reward']==1)
    for variants in by_case.values():
        earlier,later = sorted(variants.values(),key=lambda x:x.kind)
        require(earlier.base==later.base and earlier.report==later.report and
                earlier.kind.replace('_head','_tail')==later.kind,'Placement confound')
    return counts


if __name__=='__main__':
    print(json.dumps(uptake(),indent=2))
