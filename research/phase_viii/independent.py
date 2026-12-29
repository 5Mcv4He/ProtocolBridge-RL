"""Read the public bundle with stdlib only. Recount attempts, crossed cells and passes."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys


def check(value, label):
    if not value:
        raise ValueError('Inconsistent '+label)


def recount(root):
    read = lambda name: json.loads((root/name).read_bytes())
    summary = read('summary.json')
    pins = read('pins.json')
    check(set(pins)=={p.name for p in root.glob('*.ndjson.gz')},'files')
    for file,digest in pins.items():
        check(sha256((root/file).read_bytes()).hexdigest()==digest, file)
    blocks = read('design.json')['blocks']
    history = read('field-plan.json')
    field = {t['id']:t['role'] for t in history['rows']['rows']}
    blocks['field'] = dict(arms=history['arms'],test=history['input'],n=len(field)*len(history['arms']))
    actual = Counter()
    failures = Counter()
    used = set()
    splits = defaultdict(set)
    grouped = defaultdict(Counter)
    joint = defaultdict(dict)
    for block,plan in blocks.items():
        with gzip.open(root/(block+'.ndjson.gz')) as f:
            runs = [json.loads(line) for line in f]
        check(len(runs) == len(plan['arms']),block)
        for run,arm in zip(runs,plan['arms'],strict=True):
            seed,fit = arm.split('-')
            job = block+'-'+arm
            check(run['run']==job and job not in used,job)
            used.add(job)
            result = run['result']
            cfg = result['plan']
            check(cfg['files'][cfg['test']]==plan['test'] and int(seed)==cfg['seed'],'test')
            check(len(result['rows'])*len(plan['arms'])==plan['n'],job)
            actual.update(jobs=1, updates=result['steps'],fit_context=result['fit_prompt'],
                          answer_tokens=result['labels'],evaluation_context=result['prompt'])
            group=block+'-'+fit
            ids=set()
            for r,v in zip(result['rows'],run['grade']['rows'],strict=True):
                q=r['id']
                check(q==v['id'] and q not in ids and sha256(r['text'].encode()).hexdigest()==v['answer'],q)
                ids.add(q)
                actual.update(evaluations=1,generated=r['tokens'])
                good=(v['category']=='pass')
                hit=good and v['scope'] and not v['fenced']
                check(good==v['passed'] and hit==v['strict'],q)
                if block=='field':
                    damaged=field[q]=='bad'
                    check(v['reward']==(None if v['category'] in ('unknown','environment') else int(hit)),q)
                else:
                    obj,rule,mask,order = q.split('/')
                    damaged=mask!='0'
                    splits[plan['panel']].add(obj)
                    if 'errors' in v:
                        check(good==(v['errors']==0),q)
                    if mask=='3':
                        joint[group,job,obj][rule,order]=(hit,v['starter'])
                grouped[group].update(n=1,damaged=damaged,fixed=damaged and hit,
                                      preserved=not damaged and hit,strict=hit)
                if not hit:
                    failures[v['category'] if not good else 'delivery']+=1
    all_objects=[x for s in splits.values() for x in s]
    check(len(set(all_objects))==len(all_objects),'object overlap')
    four = defaultdict(list)
    for (group,job,obj),table in joint.items():
        check(len(table)==4 and len({s for _,s in table.values()})==1,job)
        four[group].append(all(hit for hit,_ in table.values()))
    for group,value in grouped.items():
        if group.startswith('field-'):
            out=summary['history']['sets'][group]
        else:
            out=summary['groups'][group]
            check(out['two_specs_two_orders']==[sum(four[group]),len(four[group])],group)
        check(all(out['total'][k]==n for k,n in value.items()),group)
    check(all(summary['combined'][k]==v for k,v in actual.items()),'cost')
    check(sum(failures.values())+sum(v['strict'] for v in grouped.values())==actual['evaluations'],'denominator')
    return dict(actual=actual,objects={k:sorted(v) for k,v in splits.items()},nonpasses=failures)


if __name__=='__main__':
    print(json.dumps(recount(Path(sys.argv[1])),sort_keys=True))
