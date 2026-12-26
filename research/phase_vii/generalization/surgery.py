"""Diagnostic transplants on H18/H28. Never add these results to raw success."""
from collections import Counter
import re
import sys
import gzip,json
from . import assembly,systems,contracts,completion,rebuild
from .holdout import REPORT
from research.phase_vi.assets import require,pin
from ..archive import save


def candidate(text,d):
    clean=re.sub(r'//[^\n]*|/\*.*?\*/',' ',text,flags=re.S)
    hits=re.findall(r'\bassign\s+'+re.escape(d)+r'\s*=\s*[^;]+;',clean)
    return hits[0] if len(hits)==1 else ''


def study(runs,mode):
    result=[]
    for part,group,obj,c,src in assembly.labels():
        if part!='test':
            continue
        g=contracts.verifier(group,c)
        ports=[r[1] for r in completion.ASSIGN.finditer(src)]
        cache={}
        def observe(names,lines):
            if any(not x for x in lines):
                return 'absent_or_ambiguous'
            full=completion.insert(src,names,'\n'.join(lines))
            if not full:
                return 'inadmissible'
            if full not in cache:
                a,b=rebuild.diagnostic(g,full)
                cache[full]=a['category'] if a['category']==b['category'] else 'disagreement'
            return cache[full]
        expected=[systems.statement(src,d) for d in ports]
        require(observe(ports,expected)=='pass','Reference extraction failed')
        probes={d:[observe([d],[f'assign {d} = {v};']) for v in ['0','~0']] for d in ports}
        require(all(s in ('transition_mismatch','pass','disagreement') for x in probes.values() for s in x),
                'Invalid constant comparison')
        records=[]
        for r in runs:
            out,=[y for y in r['result']['rows'] if y['id']==c.name+'/'+mode]
            extracted=[candidate(out['text'],d) for d in ports]
            outcomes=[observe([d],[x]) for d,x in zip(ports,extracted,strict=True)]
            records.append(dict(job=r['run'],parent=pin(out['text']),sites=outcomes,
                exact=[s==x for s,x in zip(expected,extracted,strict=True)],bundle=observe(ports,extracted)))
        result.append(dict(design=obj,signals=ports,constants=probes,records=records))
    return result


def audit(runs,mode,results,validate):
    if validate:
        require(study(runs,mode)==results,'Transplant drift')
    totals=Counter()
    groups={}
    require(len(results)==len({item['design'] for item in results})==12,'Lost design')
    for item in results:
        ports=item['signals']
        hard=[item['constants'][d]==['transition_mismatch']*2 for d in ports]
        totals.update(sites=len(ports),both_mutants_killed=sum(hard))
        for rec,run in zip(item['records'],runs,strict=True):
            require(rec['job']==run['run'] and len(rec['sites'])==len(ports),'Changed panel')
            require(rec['parent'] in [pin(v['text']) for v in run['result']['rows']
                                      if v['id'].endswith('/'+mode)],'Unknown output')
            stats=groups.setdefault(run['run'],Counter())
            stats.update(rec['sites'])
            stats.update(identical=sum(rec['exact']),n=len(ports),bundle_pass=rec['bundle']=='pass',
                bundle_available=rec['bundle'] not in ('absent_or_ambiguous','inadmissible'),
                hard_pass=sum(s=='pass' and h for s,h in zip(rec['sites'],hard,strict=True)),
                hard_non_literal=sum(s=='pass' and h and not x for s,h,x in
                                     zip(rec['sites'],hard,rec['exact'],strict=True)))
    return dict(panel=totals,by_model=groups)


if __name__=='__main__':
    name=sys.argv[1]
    mode={'assembly':'frame','holes':'all'}[name]
    runs=list(map(json.loads,gzip.open(REPORT/(name+'.ndjson.gz'))))
    result=study(runs,mode)
    print(audit(runs,mode,result,False))
    save(REPORT/(name+'-sites.ndjson.gz'),result)
