"""Account for model work, cached decisions and simulator work without adding unlike trials."""
from collections import Counter
import gzip
import json
from .review import REPORT,read,cost,digest,require


def ledger():
    lock=read(REPORT/'integrity.json')
    summary=read(REPORT/'summary.json')
    def items(file):
        p=REPORT/file
        require(digest(p)==lock[file],'Bad digest: '+file)
        if file=='sources.json':
            return [dict(result=x) for x in read(p)['runs']]
        with gzip.open(p) as stream:
            return [json.loads(line) for line in stream]
    total=Counter()
    stops=[]
    studies={}
    seen=set()
    for name,stats in summary.items():
        batch=items('sources.json' if name=='sources' else name+'.ndjson.gz')
        require(cost(batch)==stats['cost'],'Cost drift')
        counts=Counter()
        for i,row in enumerate(batch):
            key=row.get('run','sources-'+str(i))
            require(key not in seen,'Repeated job')
            seen.add(key)
            result=row['result']
            counts['model_jobs']+=1
            counts['fit_jobs']+=int(bool(row.get('updates')))
            counts['model_ms']+=round(result['seconds']*1000)
            counts['updates']+=row.get('updates',0)
            if 'rows' in result:
                require(result['steps']==row.get('updates',0),'Wrong fit count')
                counts['free_responses']+=len(result['rows'])
                counts['generated_ids']+=sum(r['tokens'] for r in result['rows'])
                counts['fit_context']+=result['fit_prompt']
                counts['label_ids']+=result['labels']
                counts['evaluation_context']+=result['prompt']
            else:
                if 'decisions' in result:
                    logical=len(result['decisions'])*2
                    actual=len({r[k] for r in result['decisions'] for k in ('shown','feedback')})
                    require(actual==result['unique'],'Cache ledger drift')
                else:
                    groups=result.get('logp',result.get('scores'))
                    actual=logical=sum(len(v) for v in groups.values())
                counts['decision_rows']+=logical
                counts['decision_inputs']+=actual
                counts['fit_context']+=result.get('context',0)
                counts['label_ids']+=result.get('trained',0)
                counts['evaluation_context']+=result.get('evaluation_tokens',result.get('tokens',0))
            stops.extend(dict(job=key,**entry) for entry in row.get('interruptions',[]))
        for key,alias in [('generated_ids','generated'),('label_ids','answer_tokens'),
                          ('evaluation_context','evaluation_context'),('fit_context','fit_context')]:
            require(counts[key]==stats['cost'][alias],'Inconsistent '+key)
        require(counts['free_responses']+counts['decision_rows']==stats['cost']['evaluations'],'Row drift')
        studies[name]=dict(counts)
        total.update(counts)
    industry={}
    sources=set()
    for file in sorted(lock):
        if file.endswith('-rejection.ndjson.gz'):
            rejected=items(file)
            sources.update(r['source'] for r in rejected)
            industry[file]=dict(jobs=len(rejected),rejected=len(rejected),
                                build_s=round(sum(r['build_s'] for r in rejected),4),simulation_s=0)
            continue
        if not file.endswith('-vcs.ndjson.gz'):
            continue
        rows=items(file)
        sources.update(r['source'] for r in rows)
        industry[file]=dict(jobs=len(rows),same=sum(r['open']==r['industrial'] for r in rows),
                            build_s=round(sum(r['build_s'] for r in rows),4),
                            simulation_s=round(sum(r['simulation_s'] for r in rows),4))
    return dict(complete=dict(total),interruptions=stops,studies=studies,
                vcs=industry,distinct_vcs_sources=len(sources))


if __name__=='__main__':
    print(json.dumps(ledger(),indent=2,sort_keys=True))
