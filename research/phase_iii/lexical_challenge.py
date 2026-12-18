"""Differential HDL lexical challenge. Only fixed, trusted controls are compiled here."""
import argparse
from collections import Counter
import json
from pathlib import Path
from types import SimpleNamespace

from task_families.lin_service import contract,controls,logic,verify as core
from task_families.sampled_service import contract as combo
from task_families.sampled_cell import generate,controls as samples,verify as rx
from task_families.decision_logic import session as sv
from . import assignment_guard as guard
from .exchange import v,require,fingerprint
from .receiver import ROOT


def histories(folder):
    """Count actual executed revisions. Do not classify rejected proposal text as HDL."""
    counts = Counter()
    for f in sorted(folder.glob('*.json')):
        d = v.read(f)
        name = d['task']['deliverable']
        if name not in guard.NAMES:
            continue
        text = d['initial'][name]
        counts['sessions'] += 1
        counts['starts_flagged'] += not guard.allowed(text.encode())
        for step in d['trace']:
            if not step['executed']:
                continue
            a = step['action']
            if a['tool']=='edit':
                text = a['content']
                counts['edits'] += 1
                counts['edits_flagged'] += not guard.allowed(text.encode())
                counts['ambiguous_edits'] += '^~' in text
            if a['tool']=='test':
                counts['tests'] += 1
                counts['tests_flagged'] += not guard.allowed(text.encode())
                if not guard.allowed(text.encode()):
                    counts['invalid_flagged'] += step['observation']['status']=='INVALID'
        if 'submission' in d:
            require(text==d['submission'],'Different revision')
            counts['submissions'] += 1
            counts['submissions_flagged'] += not guard.allowed(text.encode())
    return counts


def controls_for(role):
    for cell in map(generate.Cell,generate.RULES):
        ref = sv.convert(cell,dict(samples.examples(cell))['reference'])
        yield (cell.name,ref,cell.pins,['decision'],rx.material(cell,role),cell)
    for family,source,build in [(contract.family,controls.program,core.material),
                                (combo.family,combo.program,combo.monitor)]:
        for c in family():
            yield c.name,source(c,'reference'),c.inputs,c.outputs,build(c,role),None


def exercises():
    for role in ('public','terminal'):
        for key,ref,pins,outputs,tb,cell in controls_for(role):
            left,right = ref.split('=',1)
            rhs,tail = right.split(';',1)
            for op in ('^ ~','^~'):
                text = f"{left}= ({rhs}) {op}{pins[0]} & 1'b0;{tail}"
                nodes = logic.parse(text.encode(),pins,outputs)
                if cell:
                    emitted = sv.render(cell,nodes[0])
                    direct = emitted.split('assign b =',1)[0]+text.replace(
                        'assign decision','assign b')+'\nendmodule\n'
                else:
                    ports = SimpleNamespace(inputs=pins,outputs=outputs)
                    emitted = core.circuit(ports,nodes)
                    direct = emitted.split(';',1)[0]+';\n'+text+'\nendmodule\n'
                require(guard.allowed(text.encode())==(op=='^ ~'),'Incorrect lexical gate')
                yield dict(task=key,role=role,operator=op,source=fingerprint(text),
                           direct=fingerprint(direct),normalized=fingerprint(emitted),
                           bench=fingerprint(tb[0]),accepted=guard.allowed(text.encode())),tb,direct,emitted


def review(records,prefix=None,simulate=False):
    n = misses = 0
    for (ref,tb,direct,emitted),r in zip(exercises(),records,strict=True):
        require(r['binding']==ref,'Mismatched challenge')
        for key,rtl in [('direct',direct),('normalized',emitted)]:
            z = r[key]
            require(min(z['compile_s'],z['simulation_s'])>0,'Missing execution')
            stable = {k:x for k,x in z.items() if k not in ('compile_s','simulation_s')}
            if simulate:
                actual = rx.challenge.simulate(prefix,tb,rtl)
                require(stable=={k:x for k,x in actual.items() if k not in ('compile_s','simulation_s')},
                        'Re-execution changed')
            if key=='direct' and not ref['accepted']:
                require(z['status']=='counterexample' and z['index']==0 and z['check']=='decision'
                        and z['actual']!=z['expected'],
                        'Missed discrepancy')
                misses += 1
            else:
                require(stable==dict(status='pass',observations=tb[-1]),'False rejection or short run')
        n += 1
    require(n==72 and misses==36,'Incomplete challenge bank')
    return dict(pairs=n,divergences=misses)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    rows = [json.loads(s) for s in (ROOT/'lexical.jsonl').read_text().splitlines()]
    print(review(rows,args.prefix,args.simulate))
    for group in ('logic-study','service0','service1','scope-study','join-study','keep-study'):
        if (ROOT/group).exists():
            print(group,dict(histories(ROOT/group)))
