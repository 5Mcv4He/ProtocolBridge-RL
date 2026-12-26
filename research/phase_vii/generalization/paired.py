"""Joint free generation on two simultaneous control faults. No assembly of separate answers."""
from collections import Counter
import itertools
from pathlib import Path
from random import Random
import re
import sys
from .systems import targets,TARGETS,statement,invert,check
from .curriculum import training
from .judge import allowed
from research.phase_vi.assets import pin,require
from research.phase_vi.pipeline import write,read


def request(ports,rules,drafts,extra=''):
    return (extra+'\nRepair these two faulty assignments. One operand in each has incorrect polarity. '
        'Preserve everything else. Return only two Verilog assign statements in this order: '+
        ', '.join(ports)+'.\n'+'\n'.join(f'{rule}\n{draft}' for rule,draft in zip(rules,drafts,strict=True)))


def joint():
    # Four choices of v at each context, supplied in a bijection. Both arms
    # consume the same answers and the same set of *paired* faulty assignments.
    # Scramble bit positions on the second gate to break a shared-position cue.
    src=training(96)['last']
    rng=Random(938)
    data={'constant':[],'joint':[]}
    for i in range(48):
        # The second context index is a permutation of the last 48.
        j=48+(i+3)%48
        l,r=src[4*i:4*i+4],src[4*j:4*j+4]
        swapped=(i//2)%2
        salt=rng.randrange(4)
        def permute(x):
            return ((x//2+2*(x%2)) if swapped else x)^salt
        def permute_mask(mask):
            return permute(mask)^salt
        def dest(x):
            return x['answer'].split()[1]
        ports=[dest(l[0]),dest(r[0])]
        require(ports[0]!=ports[1],'Destination collision')
        for v in range(4):
            vals=[l[v],r[permute(v)]]
            rules=[t['prompt'].splitlines()[1] for t in vals]
            answer='\n'.join(x['answer'] for x in vals)
            for arm in data:
                mask=1 if arm=='constant' or (i//4+i)%2==0 else 2
                drafts=[l[v^mask]['answer'],r[permute(v^mask)]['answer']]
                require(all(x!=y['answer'] for x,y in zip(drafts,vals)),'Missing fault')
                data[arm].append(dict(prompt=request(ports,rules,drafts),answer=answer,
                    group=i,start=drafts,mask=[mask,permute_mask(mask)]))
    require([r['answer'] for r in data['constant']]==[r['answer'] for r in data['joint']],'Answer drift')
    require(Counter(tuple(r['start']) for r in data['constant'])==
            Counter(tuple(r['start']) for r in data['joint']),'Start drift')
    return data


def pairs(validate=False):
    test=[]
    controls=[]
    for group,c,g,legal in targets():
        ref=c.source(legal[0])
        spec=c.spec().split('Submit ')[0].split('module target')[0].strip()
        sites=TARGETS[c.family]
        ports=[s[0] for s in sites]
        for i,j in itertools.product((1,2),repeat=2):
            source=ref
            wrong=[]
            for site,v in zip(sites,[i,j]):
                old=statement(ref,site[0])
                wrong.append(invert(old,site[v]))
                source=source.replace(old,wrong[-1])
            if validate:
                checks=[check(g,source,k) for k in ('terminal','heldout')]
                require(all(y['category']=='transition_mismatch' for y in checks),'Masked defects '+c.name)
                controls.append(dict(sha=pin(source),scores=checks))
            for mode in ('system','guided','slice','located'):
                extra={'system':spec+'\n'+source,'guided':spec+'\n'+source}.get(mode,'')
                rules=[s[3] for s in sites] if mode!='system' else ['Use device requirements.']*2
                if mode=='located':
                    rules=[f'Check polarity of {s[v].lstrip("!")}. '+s[3] for s,v in zip(sites,[i,j])]
                test.append(dict(id=f'{c.name}/{i}{j}/{mode}',object=c.family,group=group,loci=[i,j],
                    source=pin(source),mode=mode,prompt=request(ports,rules,wrong,extra)))
    return dict(test=test,controls=controls)


def extract(text,destinations,src):
    parts=text.strip().split(';')
    if len(parts)!=3 or parts[-1]!='':
        return None
    lines=[x.strip()+';' for x in parts[:2]]
    if all(allowed(x,d,src) for x,d in zip(lines,destinations,strict=True)):
        return lines


def grade(test,answers):
    context={c.family:(g,c.source(l[0])) for _,c,g,l in targets()}
    cache={}
    out=[]
    def verdict(g,text):
        h=pin(text)
        if h not in cache:
            a,b=[check(g,text,s) for s in ('terminal','heldout')]
            require(a['reward'] in (0,1) and b['reward'] in (0,1),'Unknown terminal')
            cache[h]=dict(sha=h,category=a['category'] if a['category']==b['category'] else 'disagreement',
                scores=[a['reward'],b['reward']],passed=bool(a['reward'] and b['reward']))
        return cache[h]
    for row,res in zip(test,answers,strict=True):
        require(row['id']==res['id'],'Missing cases')
        obj=row['object']
        g,src=context[obj]
        expected=TARGETS[obj]
        sites=[x[0] for x in expected]
        lines=extract(res['text'],sites,src)
        item=dict(id=row['id'],category='format',passed=False)
        if lines:
            repaired=src
            local=[]
            kept=[]
            for s,k,new in zip(expected,row['loci'],lines,strict=True):
                old=statement(src,s[0])
                kept.append(re.sub(r'\s','',invert(old,s[k]))==re.sub(r'\s','',new))
                repaired=repaired.replace(old,new)
                local.append(verdict(g,src.replace(old,new))['passed'])
            item.update(verdict(g,repaired),local=local,unchanged=kept)
        out.append(item)
    return dict(rows=out,distinct=len(cache))


if __name__=='__main__':
    job=Path(sys.argv[1])
    if len(sys.argv)==3:
        write(job,joint())
        write(Path(sys.argv[2]),pairs(True))
    else:
        res=read(job/'result.json')
        report=grade(read(job.parent/res['plan']['test'])['test'],res['rows'])
        write(job/'grade.json',report)
        print(job.name,Counter((r['id'].split('/')[-1],r['passed']) for r in report['rows']))
