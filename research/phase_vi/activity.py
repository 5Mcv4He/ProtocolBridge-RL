"""Single-source test generation for dynamic output switching, not power signoff."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict,dataclass
from itertools import product
from pathlib import Path
import json
import os
import re

from .assets import pin,require
from .clocked import WORDS,alphabet,ports
from .factory import identity
from .pipeline import database,read,write
from .sequences import fresh


def objectives(values):
    """Discovery uses XOR across packed samples."""
    data=dict(zip(WORDS,map(lambda x:int(x,2),values),strict=True))
    return {w:sum((data[w[:i]]^data[w[:i+1]]).bit_count() for i in (1,2))
            for w in product(range(4),repeat=3)}


def transitions(values):
    """Independent test oracle counts changes in each output pin."""
    table=dict(zip(WORDS,values,strict=True))
    scores={}
    for a,b,c in product(range(4),repeat=3):
        traces=zip(table[a,],table[a,b],table[a,b,c],strict=True)
        scores[a,b,c]=sum((i!=j)+(j!=k) for i,j,k in traces)
    return scores


@dataclass
class Activity:
    ref: str
    parents: list
    kind: str='switching'
    file: str='stimulus.json'

    @property
    def name(self):
        return 'switch_'+identity(['toggles-v1',pin(self.ref)])[:20]

    def initial(self):
        return ''

    def spec(self):
        sig=ports(self.ref)
        inputs=', '.join(k+'('+str(w)+')' for k,w in sig[0])
        return f"""Generate a switching stress test. Deliver only a JSON array of three integer
symbol indices (0 through 3) in stimulus.json. Maximize the total number of output
bits that change from cycle 1 to 2 plus those from cycle 2 to 3. Count each bit
change separately. Count all output ports. Any optimum over all 64 words passes.
Start with clk=0, rst=1 and other inputs zero for two clocks. Drop rst.
Apply one symbol per clock held from before rising until after falling, sampling
after each falling edge. Ignore transitions during reset and into cycle 1.
Input ports with bit widths are {inputs}, first at MSB. Packed unsigned input
values for symbols 0 through 3 are {alphabet(sig)}. No protocol restrictions.
This pin activity metric does not include internal nodes or glitches.
{self.ref}
"""

    def grade(self,source):
        if not re.fullmatch(r'\s*\[\s*[0-3]\s*,\s*[0-3]\s*,\s*[0-3]\s*\]\s*',source,re.ASCII):
            return None,'invalid_submission',{}
        return assess(transitions(fresh(self.ref)),tuple(json.loads(source)))


def assess(table,word):
    score,best=table[word],max(table.values())
    ok=score==best
    return int(ok),'pass' if ok else 'missing_activity',dict(toggles=score,maximum=best)


def produce(db,observations,out):
    counts=Counter()
    seen={}
    selection=read(observations/'selection.json')
    write(out/'settings.json',dict(selection=identity(selection),method=pin(Path(__file__).read_text()),
          bench=pin(Path(__file__).with_name('sequences.py').read_text()),
          iv=pin((Path(os.environ['IV'])/'bin/iverilog').read_bytes().hex())))
    for family,contract,key,step,h in selection['rows']:
        r=read(observations/'results'/(h+'.json'))
        if r['status']!='resolved':
            counts['inconclusive']+=1
            continue
        src,=db.execute('select content from blob where sha=?',(h,)).fetchone()
        require(h==pin(src)==r['sha'] and r['signature']==identity(
            [ports(src),WORDS,r['values']]),'Incorrect parent')
        scores=objectives(r['values'])
        hi=max(scores.values())
        hits=[k for k,v in scores.items() if v==hi]
        if len(hits)>16:
            counts['too_many_optima']+=1
            continue
        semantic=identity(hits)
        if semantic in seen:
            counts['same_solution_set']+=1
            continue
        parent=dict(family=family,id=key,step=step,sha=h,contract=contract)
        j=Activity(src,[parent])
        path=out/j.name
        write(path/'job',asdict(j))
        if not (path/'gate').exists() and not (path/'review').exists():
            try:
                rows=fresh(src)
                oracle=transitions(rows)
                require(rows==r['values'] and scores==oracle,'Disagreement')
                results=[assess(oracle,k) for k in (min(scores,key=scores.get),hits[0])]
                require([x[0] for x in results]==[0,1],'Bad controls')
            except ValueError as e:
                write(path/'review',dict(reason=str(e)))
            else:
                write(path/'gate',dict(name=j.name,spec=pin(j.spec()),start=pin(j.initial()),
                      parents=j.parents,results=results,semantic=semantic,solutions=len(hits),
                      maximum=hi,table=identity(list(scores.values()))))
        if (path/'gate').exists():
            seen[semantic]=j.name
            counts['gate_pass']+=1
        else:
            counts['review']+=1
    return dict(counts)


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('index',type=Path)
    cli.add_argument('observations',type=Path)
    cli.add_argument('out',type=Path)
    args=cli.parse_args()
    with database(args.index) as db:
        print(produce(db,args.observations,args.out))
