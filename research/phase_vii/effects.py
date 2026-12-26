"""Audit label counterfactuals. A paired score requires two distinct observations to be correct."""
from collections import Counter,defaultdict
import json
from .windows import route
from .layout import layout

from .archive import load
from .transfer import transfer
from research.phase_vi.assets import require


def score(rows, pred):
    require(len(rows)==len(pred) and len(rows)%4==0, 'Invalid quartet count')
    good = [x['truth']==p for x,p in zip(rows,pred,strict=True)]
    n = len(good)
    for i in range(0,n,4):
        require([(x['swap'],x['truth']) for x in rows[i:i+4]]==[(0,0),(0,1),(1,0),(1,1)] and
                len({x['task'] for x in rows[i:i+4]})==1,'Bad quartet')
    return dict(hits=sum(good),n=n,robust=sum(all(good[i:i+4]) for i in range(0,n,4)),
                paired=sum(all(good[i:i+2]) for i in range(0,n,2)),
                answer_a=pred.count(0),invalid=pred.count(None))


def joint(scores, split):
    direct,reverse = [scores[split+'-'+k] for k in ('direct','reverse')]
    target = [0,1,0,1]
    require(len(direct)==len(reverse),'Incomplete presentation')
    return sum(direct[i:i+4]==reverse[i:i+4]==target for i in range(0,len(direct),4))


def local(doc, test):
    pred = {}
    summary = {}
    cfg = doc['config']
    require(set(cfg['eval'])==doc['scores'].keys(),'Incomplete evaluation')
    for k,z in doc['scores'].items():
        labels = [int(a<b) for a,b in z['logp']]
        require(labels==z['prediction'],'Action mismatch')
        result = score(test[k],labels)
        require(all(result[q]==z[q] for q in ('n','hits','paired','robust')), 'Metrics mismatch')
        summary[k] = result
        pred[k] = labels
    for split in {k.split('-')[0]for k in pred}:
        if split+'-reverse' in pred:
            summary[split+'-both'] = joint(pred,split)
    if 'window-raw' in pred:
        for left,right in [('raw','reordered'),('flags','swapped')]:
            if 'window-'+left not in pred:
                continue
            a,b = pred['window-'+left],pred['window-'+right]
            summary[left+'_both_orders'] = sum(
                a[i:i+4]==b[i:i+4]==[0,1,0,1] for i in range(0,len(a),4))
    if 'window-crossA' in pred:
        summary['all_layouts'] = sum(all(v[i:i+4]==[0,1,0,1] for v in pred.values())
                                     for i in range(0,len(pred['window-raw']),4))
    return summary


def single(rows, test):
    seen = set()
    choices = defaultdict(dict)
    counts = Counter()
    for r in rows:
        k,i = r['mode'],r['i']
        require(k.startswith('external-') and r['task']==test[k][i]['task'] and
                r['text']==test[k][i]['text'] and r['service']=='deepseek-flash' and
                (k,i) not in seen,'Single call drift')
        seen.add((k,i))
        choices[k][i] = {'A':0,'B':1}.get(r['answer'].strip())
        counts.update({q:r['usage'][q] for q in ('total_tokens','prompt_tokens','completion_tokens',
                                                 'prompt_cache_hit_tokens')})
        counts['requests'] += 1
        counts['seconds'] += r['seconds']
    pred = {k:[d[i] for i in range(len(test[k]))] for k,d in choices.items()}
    counts['cold_micro'] = 2*counts['prompt_tokens']+8*counts['completion_tokens']
    return dict(usage=counts, scores={k:score(test[k],v) for k,v in pred.items()},
                both=joint(pred,'external'))


def evaluate():
    panel = list(load('wave'))
    new = list(load('transfer'))
    data = transfer(panel,new)
    routed = route(panel,new)
    data['train'].update(routed['train'])
    data['test'].update(routed['test'])
    panels = layout(panel,new)
    data['train'].update(panels['train'])
    data['test'].update(panels['test'])
    aborted, = load('interrupted')
    arm = aborted['config']['arm']
    fit_text = {q['text'] for q in data['train'][arm]}
    test_rows = [q for q in data['test']['window-flags']]
    overlap = sum(q['text'] in fit_text for q in test_rows)
    require(overlap==len(test_rows) and not aborted['steps'], 'Unexplained stop')
    runs = {}
    costs = Counter()
    for r in load('learning'):
        key = r['run']
        require(key not in runs, 'Repeated learning run')
        if r['trained']:
            n = len(data['train'][r['config']['arm']])
            require(n*r['config']['epochs']==r['trained'],'Different exposure')
        costs.update(fits=int(bool(r['trained'])),decisions=r['trained'],context=r['context'],
                     evaluation_tokens=r['evaluation_tokens'],seconds=r['seconds'],jobs=1)
        runs[key] = dict(scores=local(r,data['test']), seconds=r['seconds'], context=r['context'],
                         actions=r['trained'],size=r['config']['size'],arm=r['config']['arm'])
    return dict(single=single(load('single'),data['test']),local=runs, cost=costs,
                interrupted=dict(run=aborted['run'],distinct=len(fit_text),overlap=overlap))


if __name__=='__main__':
    print(json.dumps(evaluate(),sort_keys=True))
