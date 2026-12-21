"""Count distinct decision problems and token collisions without exporting target text."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
import json
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze,require,digest as sha
from . import consume,semantics as sem,policy_audit

INPUTS = ('problem','normalized','input','prompt')
OUTPUTS = ('target','text_label','label')


def documents(base,summary):
    from .consolidate import PANELS
    def batches(path,digest):
        for item in consume.authenticated(path,digest):
            folder = path.parent/item['batch']
            seal = json.loads((folder/'seal.json').read_bytes())
            require(sha(folder/'seal.json')==item['seal'],'Changed seal')
            for d in consume.authenticated(folder/'records.jsonl',seal['evidence']):
                yield item['batch'],d
    for bank,pin in PANELS:
        yield from batches(base/'calibration'/(bank.stem+'-12.jsonl'),pin)
    for r in consume.authenticated(base/'development'/summary['manifest'],summary['development']):
        yield from batches(base/'development'/r['index'],r['sha256'])
    for name in ('formal','extra'):
        if summary.get(name):
            yield from batches(base/summary[name+'_index'],summary[name])


def identify(r,d,encode):
    task = d['slot']
    file = r['file']
    spec,start = (d['initial'][k] for k in ('spec.md',file))
    require(set(d['initial'])=={'spec.md',file} and d['audit']['reward']==r['reward']
            and task['trial']==r['trial'] and fingerprint(start)==task['initial']==r['initial']
            and fingerprint(spec)==task['spec']==r['spec'] and task['task']==r['task']
            and bool(d['calls']) and r['requests']==len(d['calls']),'Input identity drift')
    meta = sem.identity(spec,file,start,r['family'],r['component'],r['task'],r['activity'],
                        [r['parent_trial']] if r.get('parent_trial') else ())
    result = dict(meta,trial=r['trial'],study_role=r['study_role'],joint=r['joint'],
                  config=r['config'],first_request=d['calls'][0]['request'],
                  eligibility=r['eligibility']['outside_panels'],reward=r['reward'])
    submitted = r['submitted']
    require(submitted==('submission' in d),'Unknown submission')
    answer = d.get('submission','')
    chat = policy_audit.messages(spec,file,start,answer)
    result.update(input=sem.key(chat[:2]),prompt=sem.key(encode(chat[:2])))
    if submitted:
        require(fingerprint(answer)==r['source'],'File identity drift')
        result.update(sem.identify(meta,chat,encode),delivery=r['source'])
    return result


def counts(rows):
    dimensions = (*INPUTS,*OUTPUTS,'first_request','initial','spec','delivery','contract',
                  'config','source','template','joint','objective')
    return dict(launches=len(rows),submitted=sum('delivery' in r for r in rows),
                distinct={k:len({r[k] for r in rows if k in r}) for k in dimensions})


def connected(rows):
    """Labels can connect whole problems, including negative and empty outcomes."""
    anchors = {}
    index = []
    for row in rows:
        data = {k:row[k] for k in INPUTS}
        for k in OUTPUTS:
            data[k] = row.get(k,'absent/'+row['trial'])
        index.append(dict(data,record=row))
    for group in sem.groups(index,INPUTS+OUTPUTS):
        name = min(x['problem'] for x in group)
        for x in group:
            anchors[x['record']['trial']] = name
    return anchors


def report(rows):
    require(len({r['trial'] for r in rows})==len(rows),'Repeated input row')
    ids = connected(rows)
    panel = [r for r in rows if r['study_role']=='standard']
    anchors = {ids[r['trial']] for r in panel}
    for r in rows:
        r['collision_group'] = ids[r['trial']]
        r['panel_collision'] = r['collision_group'] in anchors
    eligible = [r for r in rows if r['eligibility']]
    labels = defaultdict(set)
    for r in rows:
        if 'delivery' in r:
            labels[r['label']].add(r['delivery'])
    return dict(all=counts(rows),success=counts([r for r in rows if r['reward']==1]),
                standard=counts(panel),outside_panels=counts(eligible),groups=len(set(ids.values())),
                largest=max(Counter(ids.values()).values()),
                additional_conflicts=sum(r['panel_collision'] for r in eligible),
                different_files_same_label=sum(len(v)>1 for v in labels.values()),
                by_role={k:counts([r for r in rows if r['study_role']==k])
                         for k in sorted({r['study_role'] for r in rows})})


def collect(root,pin,index,codec,formal=None,extra=None):
    scope = consume.single(consume.authenticated(root/'summary.jsonl',pin))['scope'].copy()
    scope['manifest'] = index.name
    base = index.parent.parent
    for k,p in [('formal',formal),('extra',extra)]:
        if scope.get(k):
            require(p is not None,'Missing '+k+' manifest')
            scope[k+'_index'] = p.relative_to(base)
    rows = {r['trial']:r for r in consume.rows(root,pin,phase='V')}
    for name,d in documents(base,scope):
        r = rows.pop(d['slot']['trial'])
        require(name==r['window'],'Unrelated window')
        yield identify(r,d,codec)
    require(not rows,'Unmatched interactions')


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    for k in ('root','index','tokenizer','out'):
        p.add_argument(k,type=Path)
    p.add_argument('--sha256',required=True)
    p.add_argument('--formal',type=Path)
    p.add_argument('--extra',type=Path)
    a = p.parse_args()
    records = list(collect(a.root,a.sha256,a.index,sem.chatml(a.tokenizer),a.formal,a.extra))
    totals = report(records)
    a.out.mkdir(exist_ok=False)
    hashed = freeze(a.out/'identities.jsonl',records)
    print(freeze(a.out/'summary.jsonl',[dict(root=a.sha256,tokenizer=sem.VOCAB,
                 template=sem.TEMPLATE,totals=totals,identities=hashed)]))
