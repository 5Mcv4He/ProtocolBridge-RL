"""Prove equality of acceptance predicates, not of the information seen while solving."""
import argparse
from collections import defaultdict
from functools import lru_cache
import json
import subprocess

from . import masking as m, separator_sat
from .exchange import require,v,fingerprint
from .receiver import ROOT


def accepting(t):
    return tuple(''.join(map(str,b[1:])) for b in m.case.classes(t.c)[t.goal])


def group(t):
    return v.api.digest(dict(pins=t.c.inputs,high=accepting(t)))


def plans():
    pairs = defaultdict(list)
    for t in m.case.cases():
        pairs[group(t)].append(t)
    require(len(pairs)==9,'Changed number of predicates')
    for key,items in pairs.items():
        left,right = items
        require(left.c.kind==right.c.kind and left.c.variant!=right.c.variant
                and left.c.inputs==right.c.inputs and accepting(left)==accepting(right)
                and 0<len(accepting(left))<1024,'Non-comparable objectives')
        body = []
        links = []
        for tag,t in zip('ab',items,strict=True):
            body.append(m.verify.bank(t.c).replace('module policy','module '+tag))
            for j in range(4):
                pins = ["1'b0"]+[f'cmds[{i}]' for i in reversed(range(10))]
                pins += [f'{tag}{j}out[{i}]' for i in reversed(range(3))]
                links.append(f'wire [2:0] {tag}{j}out; {tag}{j} u{tag}{j}('+','.join(pins)+');')
            links.append('wire [2:0] '+tag+'flags={'+
                         ','.join(f'({tag}{j}out!={tag}0out)' for j in range(1,4))+'};')
            links.append(f"wire {tag}ok=({tag}flags==3'b{t.goal});")
        body.append('module test(input [9:0] cmds,output mismatch,separated);')
        body += links
        body.append('wire expected='+' || '.join(f"(cmds==10'b{bits})" for bits in accepting(left))+';')
        body.append('assign mismatch=(aok!=expected)||(bok!=expected);')
        body.append('assign separated=aok && bok; endmodule')
        words = [tuple(map(int,'0'+f'{i:010b}')) for i in range(1024)]
        changed = sum(len({m.case.signature(m.case.outcome(t.c,b)) for t in items})>1 for b in words)
        require(0<changed<1024,'Unexpected signature relation')
        source = '\n'.join(body)
        yield dict(tasks=[t.name for t in items],acceptance=key,cardinality=len(accepting(left)),
                   different_signatures=changed,source=fingerprint(source)),source


@lru_cache(maxsize=1)
def lookup():
    data = [json.loads(s) for s in (ROOT/'interaction-sat.jsonl').read_text().splitlines()]
    out = {}
    for (ref,_),row in zip(plans(),data,strict=True):
        require(ref.items()<=row.items() and row['solver']=='Yosys 0.72' and row['seconds']>0
                and row['result']=='equal_and_nonempty','Unbound solver observation')
        for task in row['tasks']:
            require(task not in out,'Repeated mapping')
            out[task] = row['acceptance']
    require(len(out)==18,'Incomplete map')
    return out


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--yosys')
    args = parser.parse_args()
    if args.yosys:
        version = subprocess.check_output([args.yosys,'-V'],text=True).split(' (')[0]
        for meta,body in plans():
            print(json.dumps(dict(meta,solver=version,seconds=separator_sat.solve(args.yosys,body),
                                  result='equal_and_nonempty')),flush=True)
    else:
        print(json.dumps(lookup(),sort_keys=True))
