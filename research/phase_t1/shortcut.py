"""Measure recoverability from faulty syntax, withholding all natural-language rules."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from research.phase_t0.audit import load,dump,file_digest
from .build import assignment,render,expr
from .verify import parse,grade


def literals(t,change):
    if isinstance(t,str):
        return change(t,False)
    if t[0]=='~' and isinstance(t[1],str):
        return change(t[1],True)
    return (t[0],*(literals(x,change) for x in t[1:]))


def skeleton(name,text):
    return literals(parse(name,text),lambda pin,sign:pin)


def prior(train):
    votes=defaultdict(Counter)
    for x in train:
        name=x['object']
        def count(pin,sign):
            votes[name,pin][sign]+=1
            return pin
        literals(parse(name,x['answer']),count)
    return votes


def repair(votes,name,initial):
    if not initial:
        return ''
    def predict(pin,sign):
        counts=votes.get((name,pin),{})
        if counts and counts.get(True,0)!=counts.get(False,0):
            sign=counts.get(True,0)>counts.get(False,0)
        return ('~',pin) if sign else pin
    tree=literals(parse(name,initial),predict)
    return assignment(name,render(tree))


def audit(train,items,prefix):
    votes=prior(train)
    result=[]
    for x in items:
        name=x['object']
        initial=x['initial']
        # Input to predictor excludes prose, task ID, index, evaluation labels and oracle.
        prediction=repair(votes,name,initial)
        score=grade(x,prediction,prefix)
        # Separate generator-aware diagnostic. Never used for predicting or training.
        hits=[]
        if initial:
            clue=skeleton(name,initial)
            hits=[i for i in range(32) if skeleton(name,assignment(name,expr(name,i)))==clue]
        result.append(dict(id=x['id'],level=x['level'],object=name,compatible=len(hits),
                           target_in_set=x['index'] in hits,**score))
    return result


def run(storage,assets,output):
    d=storage/'data'
    files=[d/'panel-v1/dev.jsonl',d/'r1-v1/dev.jsonl',d/'r2-v1/dev.jsonl']
    training=d/'panel-v1/train.jsonl'
    items=[x for f in files for x in load(f)]
    result=audit(list(load(training)),items,assets/'icarus')
    assert not output.exists()
    dump(output,dict(source=file_digest(Path(__file__)),train=file_digest(training),
                     files=[file_digest(f) for f in files],results=result))
    for k in sorted({x['level'] for x in result}):
        rows=[x for x in result if x['level']==k]
        print(k,len(rows),'prior',sum(x['reward']==1 for x in rows),
              'unique',sum(x['target_in_set'] and x['compatible']==1 for x in rows))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('storage','assets','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    run(a.storage,a.assets,a.out)
