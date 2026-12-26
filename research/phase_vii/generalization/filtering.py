"""Intervene on information processing at fixed measurement budgets and fixed weights."""
from random import Random
from research.phase_vi.assets import require
from .adaptive import questions
from .execution import replay
from ..archive import load


def inputs(panel):
    occupied={tuple(sorted(r['pair'])) for k in ['wave','transfer'] for r in load(k)}
    rng=Random(31205)
    test={}
    for obj in panel:
        for k,item in enumerate(obj['trials']):
            while True:
                symbols=rng.sample(range(256),2)
                h=tuple(sorted(symbols))
                if h not in occupied:
                    occupied.add(h)
                    break
            for tag,code in [('bits',['0','1']),('alias',[f'{x:03}' for x in symbols])]:
                matrix=item['matrix']
                key=obj['object']+'/'+str(k)
                before,after=questions(matrix,key,code)
                test.setdefault(tag+'_raw',[]).extend(before)
                test.setdefault(tag+'_identify',[]).extend(after)
                for q in before:
                    subset=[[code[a],code[b]] for b0,a,b in matrix if b0==q['bit']]
                    for mode in ['rows','columns']:
                        if mode=='rows':
                            text=('Two RTL versions. Predictions per row (A B): '+
                                  '; '.join(' '.join(r) for r in subset)+
                                  '. Which next test A or B distinguishes the two versions still possible?')
                        else:
                            text=('Which test separates the two RTLs? '+
                                  ' | '.join(f'{l}: {v} vs {w}' for l,(v,w) in zip('AB',zip(*subset)))+
                                  ' Answer A or B.')
                        test.setdefault(tag+'_'+mode,[]).append(dict(q,text=text))
    return dict(train={},test=test)


def evaluate(panel,checks,test,values):
    out={}
    for tag in ('bits','alias'):
        key=tag+'_identify'
        last=values[key]
        for fmt in ('raw','rows','columns'):
            name=tag+'_'+fmt
            answers=[int(a<b) for a,b in values[name]]
            solved={r['key']:True for r in test[name]}
            ready={}
            for q,a in zip(test[name],answers,strict=True):
                ready[q['key'],q['bit']]=q['truth']==a
            local=hits=0
            for q,(a,b) in zip(test[key],last,strict=True):
                match=int(a<b)==q['truth']
                ok=match and ready[q['key'],q['bit']]
                solved[q['key']] &= ok
                hits+=ok
                local+=match
            engineering=list(replay(panel,checks,{name:test[name],'identify':test[key]},
                                    {name:values[name],'identify':last},name))
            require(all(r['passed']==r['exact'] for r in engineering),'Scoring shortcut')
            out[name]=dict(probe=sum(ready.values()),readout=local,solved=hits,robust=sum(solved.values()),
                unique=len({q['text'] for q in test[name]}),
                delivered=sum(r['passed'] for r in engineering),delivered_by_design={
                obj['object']:sum(r['passed'] for r in engineering if r['key'].split('/')[0]==obj['object'])
                for obj in panel if obj['trials']})
    return out
