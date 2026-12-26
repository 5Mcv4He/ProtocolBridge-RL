"""Factor adaptive probing into a test decision and conditional localization.

All decision nodes are enumerated. An unsuccessful choice ends the episode,
irrespective of the policy output at a counterfactual second node.
"""
from collections import Counter
from pathlib import Path
from random import Random
import sys
from ..archive import load
from research.phase_vi.assets import require
from research.phase_vi.pipeline import read,write


def branches(matrix):
    require(len(matrix)==4 and len(set(map(tuple,matrix)))==4,'Indistinct candidate')
    for bit in (0,1):
        ids=[i for i,r in enumerate(matrix) if r[0]==bit]
        require(len(ids)==2,'Unbalanced first probe')
        a,b=(matrix[i] for i in ids)
        valid,=[j for j in (1,2) if a[j]!=b[j]]
        yield bit,ids,valid


def questions(mat,key,code=('0','1'),render='table'):
    picks=[]
    matches=[]
    rows=[[code[k] for k in r] for r in mat]
    for bit,ids,j in branches(mat):
        signal=code[bit]
        if render=='table':
            table='; '.join(' '.join(r) for r in rows)
            text=(f'Four RTL versions. Predictions per row (initial A B): {table}. '
                  f'Initial observation {signal}. Which next test A or B distinguishes '
                  'the two versions still possible?')
        else:
            table='; '.join(f'I={i} A={a} B={b}' for i,a,b in rows)
            text=(f'Measured I={signal}. Pin forecasts: {table}. '
                  'Which experiment separates remaining candidates? Answer A or B.')
        picks.append(dict(key=key,bit=bit,text=text,truth=j-1))
        x,y=(rows[i][j] for i in ids)
        for local,idx in enumerate(ids):
            z=rows[idx][j]
            text=(f'Two surviving versions predict A={x} B={y}. Measured: {z}. '
                  'Which revision matches? Answer A or B.')
            matches.append(dict(key=key,bit=bit,row=idx,text=text,truth=local))
    require(picks[0]['truth']!=picks[1]['truth'],'Static test suffices')
    return picks,matches


def training():
    pairs=[r['pair'] for r in load('wave') if r['split']=='fit'][:160]
    require(len(set(tuple(sorted(p)) for p in pairs))==160,'Training source drift')
    rng=Random(44391)
    train={'fixed':[],'balanced':[]}
    order=list(range(len(pairs)))
    rng.shuffle(order)
    for i,pair in enumerate(pairs):
        # Identical revision order and observed symbols; permute only experiment wiring.
        u,v=rng.randrange(2),rng.randrange(2)
        mat=[[0,0,v],[0,1,v],[1,u,0],[1,u,1]]
        rng.shuffle(mat)
        for arm,rows in train.items():
            m=mat if arm=='fixed' or order[i]%2==0 else [[a,c,b] for a,b,c in mat]
            probes,readouts=questions(m,i,tuple(f'{v:03}' for v in pair))
            # Two decision nodes and a balanced pair of localization examples per update.
            offset=2*(i%2)
            rows.extend(probes+readouts[offset:offset+2])
    require([x['text'] for x in train['fixed'] if 'row' in x]==
            [x['text'] for x in train['balanced'] if 'row' in x],'Unmatched readout')
    return train


def corpus(trees):
    test={'table':[],'named':[],'identify':[]}
    for r in trees:
        for k,t in enumerate(r['trials']):
            key=r['object']+'/'+str(k)
            for mode in ('table','named'):
                first,last=questions(t['matrix'],key,render=mode)
                test[mode].extend(first)
            test['identify'].extend(last)
    train=training()
    inputs={x['text'] for rows in train.values() for x in rows}
    require(not any(x['text'] in inputs for rows in test.values() for x in rows),'Leaked question')
    return dict(train=train,test=test)


def outcomes(tests,logits):
    pred={mode:[int(a<b) for a,b in v] for mode,v in logits.items()}
    correct={}
    for mode,questions in tests.items():
        correct[mode]={(r['key'],r['bit'],r.get('row')):p==r['truth']
            for r,p in zip(questions,pred[mode],strict=True)}
        require(len(correct[mode])==len(questions),'Repeated node')
    results={}
    for mode in ('table','named'):
        by={}
        for (key,bit,row),localized in correct['identify'].items():
            d=by.setdefault(key,Counter())
            good=correct[mode][key,bit,None]
            d.update(n=1,experiment=int(good),localization=int(localized),solved=int(good and localized))
        results[mode]={k:dict(v,robust=int(v['solved']==4),both=int(v['experiment']==4)) for k,v in by.items()}
    return results


if __name__=='__main__':
    data=corpus(read(Path(sys.argv[1])))
    print({k:(len(v),len(set(x['text'] for x in v))) for k,v in data['test'].items()})
    write(Path(sys.argv[2]),data)
