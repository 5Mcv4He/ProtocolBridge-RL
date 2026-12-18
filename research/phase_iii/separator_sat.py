"""Check the entire accepted shortest language against unrolled two-state HDL."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import subprocess
import tempfile
import time
from task_families.lin_sequence import catalog, sim
from .exchange import fingerprint, require


def build(case, words):
    """No live-state transition or distance from the BFS enters the HDL checker."""
    c = case.c
    commands = sim.SIGNALS[c.kind]
    depth = len(words[0])
    require(len(commands)==8 and 2<=depth<=4 and len(case.devices)==3, 'Bad domain')
    width = 3*depth
    src = []
    for i,d in enumerate(case.devices):
        text = d.source or sim.controls.program(c,'alternate')
        tree = sim.logic.parse(text.encode(),c.inputs,c.outputs)
        src.append(sim.verify.circuit(c,tree).replace('module policy(',f'module p{i}('))
    src.append(f'module test(input [{width-1}:0] cmds, output mismatch, output separated);')
    # The environment chooses exactly one of eight commands per cycle.
    states = {'mailbox':['valid','sticky'],'notify':['pending'],'reply':['busy']}[c.kind]
    for j in range(depth):
        for k in c.inputs:
            if k in states:
                continue
            on = [f"(cmds[{3*j+2}:{3*j}]==3'd{a})" for a,(_,fields) in enumerate(commands.items())
                  if k in fields.split()]
            src.append(f"wire {k}_{j} = "+(' | '.join(on) or "1'b0")+';')
        for i in range(3):
            q = f'y{i}_{j}'
            prev = f'y{i}_{j-1}'
            for k in states:
                value = "1'b0"
                if j>0:
                    value = {'busy':prev+'[0]', 'pending':prev+'[1]', 'sticky':prev+'[0]',
                             'valid':f'{prev}[1] | (valid{i}_{j-1} & ~{prev}[2])'}[k]
                src.append(f'wire {k}{i}_{j} = {value};')
            inputs = [f'{k}{i}_{j}' if k in states else f'{k}_{j}' for k in c.inputs]
            ports = inputs+[q+'[2]',q+'[1]',q+'[0]']
            src.append(f'wire [2:0] {q}; p{i} u{i}_{j}({",".join(ports)});')
    def distinct(n):
        return ' & '.join('('+' | '.join(f'(y{a}_{j} != y{b}_{j})' for j in range(n))+')'
                          for a,b in combinations(range(3),2))
    require(all(len(w)==depth for w in words) and len(set(words))==len(words),'Bad answer list')
    hits = [sum(list(commands).index(k)<<(3*j) for j,k in enumerate(w)) for w in words]
    src.append('wire listed = '+' | '.join(f"(cmds == {width}'d{x})" for x in hits)+';')
    src.append('assign separated = '+distinct(depth)+';')
    # Every shorter sequence can be extended. A difference in histories persists.
    src.append('assign mismatch = (separated ^ listed) | ('+distinct(depth-1)+');')
    return '\n'.join(src+['endmodule',''])


def solve(yosys, body):
    script = ('read_verilog test.v; prep -top test -flatten; check -assert; '
              'sat -verify -prove mismatch 0; sat -set separated 1 -show cmds')
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,'test.v').write_text(body)
        t = time.monotonic()
        p = subprocess.run([yosys,'-p',script],cwd=tmp,timeout=30,text=True,
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        seconds = round(time.monotonic()-t,4)
        require(not p.returncode and p.stdout.count('SAT proof finished - no model found: SUCCESS!')==1
                and p.stdout.count('SAT solving finished - model found:')==1,
                'SAT check failed or vacuous: '+p.stdout[-350:])
        return seconds


def plans():
    for words,members in catalog.unique():
        for case in members:
            body = build(case,words)
            yield dict(task=case.name,unroll=fingerprint(body),language=fingerprint(json.dumps(words)),
                       minimum=len(words[0]),accepted=len(words)),body


def validate(rows):
    expected = [x for x,_ in plans()]
    require(len(rows)==len(expected)==44,'Incomplete SAT confirmation')
    for item,ref in zip(rows,expected,strict=True):
        require(item==dict(ref,seconds=item['seconds'],solver=item['solver'],
                           result='equal_no_shorter_and_reachable')
                and 0<item['seconds']<=30 and item['solver'].startswith('Yosys '),'Unbound result')
    return dict(tasks=len(rows),seconds=round(sum(r['seconds'] for r in rows),3))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--yosys')
    a = p.parse_args()
    if a.yosys:
        version = subprocess.check_output([a.yosys,'-V'],text=True).split(' (')[0]
        for ref,body in plans():
            print(json.dumps(dict(ref,seconds=solve(a.yosys,body),solver=version,
                                  result='equal_no_shorter_and_reachable')),flush=True)
    else:
        path = Path('experiments/phase-iii/separator-sat.jsonl')
        print(validate([json.loads(line) for line in path.read_text().splitlines()]))
