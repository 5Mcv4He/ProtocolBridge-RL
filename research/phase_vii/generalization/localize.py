"""Test if supervision transfers from controlled scheduling errors to archived edits."""
from collections import Counter
from random import Random
from pathlib import Path
import gzip
import json
import re
import sys
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import read,write
from . import order_probe as probe,edge_cases
from .holdout import REPORT

ASK=('Review blocking assignments in always_comb. Identify a variable that is read before its '
     'first assignment in the same block. Return only its identifier, or NONE if no such fault.')


def render(rows):
    return ('module target(input logic [7:0] data, input logic go, output logic result);\n'
            'logic '+', '.join(sorted(r.split()[0] for r in rows))+';\n'
            'always_comb begin\n'+'\n'.join('  '+line for line in rows)+
            '\n  result = '+ ' ^ '.join(sorted(r.split()[0] for r in rows))+';\nend\nendmodule')


def train(validate=False):
    rng=Random(3619)
    words='held accept ready active empty busy push pop full fault clear mask select last issue done retire grant waiting store valid retry count_q strobe sample en load flush'.split()
    output={'tail':[],'varied':[]}
    for j in range(96):
        width=5+j%4
        names=rng.sample(words,width)
        key=names.pop()
        use=rng.randrange(width-2)
        rhs=[f'data[{k}]' for k in range(width)]
        subject=f'{key} = go ^ data[{j%8}];'
        rows=[f'{s} = {rhs[i]};' for i,s in enumerate(names)]
        rows[use]=f'{names[use]} = {key} & {rhs[use]};'
        for arm,group in output.items():
            for bad in [0,1]:
                idx=(width-1 if arm=='tail' else rng.randrange(use+1,width)) if bad else use
                src=render(rows[:idx]+[subject]+rows[idx:])
                if validate:
                    ref=probe.lint(src)
                    require(ref['exit']==0 and [s for _,s in ref['positions']]==([key] if bad else []),
                            'Unconfirmed synthetic example')
                group.append(dict(prompt=ASK+'\n'+src,answer=key if bad else 'NONE'))
    require(all(len(set(v['prompt'] for v in rows))==192 for rows in output.values()),'Prompt repeat')
    require([x['answer'] for x in output['tail']]==[x['answer'] for x in output['varied']],'Label drift')
    return output


def tasks(panel):
    held={r['source']:(c,src) for r,_,c,_,src in edge_cases.failures()}
    rows=[]
    answers={}
    def add(k,source,label,family,mode,trial):
        msg=ASK+'\n'+source
        rows.append(dict(id=k,prompt=msg,mode=mode,group=family,trial=trial))
        answers[k]=label
    for item in panel:
        if len(item['positions'])!=1:
            continue
        src=probe.strip_comments(probe.lookup(item))
        line,signal=item['positions'][0]
        key=item['sha']
        group=item['family'] or 'unmapped'
        add(key+'/file',src,signal,group,'file',key in held)
        add(key+'/line',f'Compiler warning on this line:\n{src.splitlines()[line-1]}',
            signal,group,'line',key in held)
        if key in held:
            c,s=held[key]
            add(key+'/corrected',probe.strip_comments(edge_cases.patch(c,s)),'NONE',group,'corrected',True)
    require(len(rows)==len(answers)==288,'Unexpected panel size')
    return dict(test=rows),answers


def controls(panel):
    train(True)
    rows,truth=tasks(panel)
    for row in rows['test']:
        if row['mode']=='corrected':
            result=probe.lint(row['prompt'][len(ASK)+1:])
            require(not result['positions'] and result['exit']==0,'Not a clean repair')
    return dict(teachers=384,archived=len(panel),labels=pin(str(sorted(truth.items()))))


def grades(panel,answers):
    tests,truth=tasks(panel)
    out=[]
    for x,y in zip(tests['test'],answers,strict=True):
        require(x['id']==y['id'],'Output misaligned')
        t=y['text'].strip()
        out.append(dict(id=x['id'],response=pin(t),passed=t==truth[x['id']],none=t=='NONE',
                        valid=bool(re.fullmatch(r'[a-zA-Z_]\w*',t))))
    return dict(rows=out)


def analysis(runs,panel,control,validate):
    from .review import model,arms
    if validate:
        for old,new in zip(panel,probe.replay(panel),strict=True):
            require(old['positions']==new['positions'] and old['exit']==new['exit'],'Compiler drift')
        require(controls(panel)==control,'Label drift')
    trainset=train()
    test,labels=tasks(panel)
    require(len(runs)==5 and {r['run'] for r in runs}==arms('locate',trainset),'Unexpected run')
    results={}
    for r in runs:
        x=model(r,{'locate-fit.json':trainset,'locate-test.json':test},'sft')
        cfg=x['plan']
        require(cfg['size']=='15' and cfg['max_tokens']==16 and cfg['lr']==5e-5 and
                'adapter' not in cfg,'Unmatched learners')
        require(r['grade']==grades(panel,x['rows']),'Regrade mismatch')
        per={}
        for t,y in zip(test['test'],r['grade']['rows'],strict=True):
            for key in [t['mode'],t['mode']+'/'+t['group']]:
                per.setdefault(key,Counter()).update(n=1,correct=y['passed'],none=y['none'],valid=y['valid'])
        results[r['run']]=per
    return results


if __name__=='__main__':
    folder=Path(sys.argv[1])
    panel=list(map(json.loads,gzip.open(REPORT/'order-diagnostics.ndjson.gz')))
    if len(sys.argv)>2:
        check=controls(panel)
        write(folder/'locate-check.json',check)
        write(folder/'locate-fit.json',train())
        write(folder/'locate-test.json',tasks(panel)[0])
        print(check)
    else:
        result=grades(panel,read(folder/'result.json')['rows'])
        write(folder/'grade.json',result)
        print(folder.name,Counter(x['id'].split('/')[-1] for x in result['rows'] if x['passed']))


def lexical(text, line=False):
    """An intentionally weak baseline, not an HDL parser or a diagnostic."""
    assign=r'\b([a-zA-Z_]\w*)\s*(?:\[[^;\]]+\])?\s*(?<![!<>=])=(?!=)'
    if line:
        hit=re.search(assign,text)
        return hit[1] if hit else 'NONE'
    for region in re.split(r'\balways_comb\b',text)[1:]:
        region=re.split(r'\b(?:always_ff|always|assign|endmodule)\b',region)[0]
        seen=set()
        for m in re.finditer(assign,region):
            if m[1] in seen:
                continue
            seen.add(m[1])
            if re.search(r'\b'+re.escape(m[1])+r'\b',region[:m.start()]):
                return m[1]
    return 'NONE'


def diagnostic_slice(panel,runs):
    """Split other lint errors out, retain common labels and measure paired successes."""
    tests,labels=tasks(panel)
    status={r['sha']:r['exit'] for r in panel}
    out={}
    default=Counter(labels[t['id']] for t in tests['test'] if t['mode']=='file').most_common(1)[0][0]
    for name,answers in [('line_or_block',None),('modal_in_sample',None)]+[
            (r['run'],r['result']['rows']) for r in runs]:
        result={}
        for j,t in enumerate(tests['test']):
            key=t['id']
            if answers is not None:
                pred=answers[j]['text'].strip()
            elif name=='line_or_block':
                pred=lexical(t['prompt'].split('\n',1)[1],t['mode']=='line')
            else:
                pred=default
            group='patched' if t['mode']=='corrected' else (
                'other_lint_error' if status[key.split('/')[0]] else 'no_lint_error')
            bucket=result.setdefault(group,{})
            bucket.setdefault(key.split('/')[0],{})[t['mode']]=pred==labels[key]
        out[name]={group:dict(n=len(rows),both=None if group=="patched" else sum(all(v.values()) for v in rows.values()),
                   **{k:sum(v[k] for v in rows.values()) for k in next(iter(rows.values()))})
                   for group,rows in result.items()}
    return out
