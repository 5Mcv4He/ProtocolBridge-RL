"""Place a declarations-only condition between an interface and a functioning component."""
from functools import cached_property
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from research.phase_ii.audit import fingerprint,require
from research.phase_iv.delivery import configuration
from .channels import v
from .frames_entry import FRAMES
from .handoffs_entry import HANDOFFS
from .slots_entry import SLOTS

SOURCES = (FRAMES,HANDOFFS,SLOTS)


def declarations(p):
    require(not p.observer,'Study restricted to devices')
    text = p.source('scaffold')
    require(text.startswith(p.header),'Unknown starting interface')
    lines = [line for line in text[len(p.header):].splitlines() if line.startswith('logic ')]
    require(lines and all(re.fullmatch(r'logic (?:\[\d+:0\] )?\w+(?:, \w+)*;',x) for x in lines),
            'Expected only uninitialized state')
    return p.header+'\n'.join(lines)+'\nendmodule\n'


ROOT = Path(__file__).resolve().parents[2]/'experiments/phase-v'
PANEL = ROOT/'declared-states.jsonl'
CONTROLS = ROOT/'declared-controls.jsonl'


class Grade:
    @staticmethod
    def identity():
        return {k:d for b in SOURCES for k,d in b.engine.Grade.identity().items()}


class DeclarationBank:
    stem = 'declarations'
    engine = sys.modules[__name__]

    @staticmethod
    def receipts():
        return [Path(__file__),PANEL,CONTROLS,*[p for b in SOURCES for p in b.receipts()]]

    @cached_property
    def items(self):
        require(v.sha(PANEL)=='d22bd8e6741dd694f4a9777cd5d2724aee5c0d4c2306da85eb6d9a73fc43768e'
                and v.sha(CONTROLS)=='107b67d6d17dd30dee0dd1ece1e699962066eb391e9a04fee00c5b7c168cd3bc',
                'Changed declaration panel')
        rows = []
        for b in SOURCES:
            for item,s,p in b.catalog():
                if p.observer or s['origin']!='scaffold':
                    continue
                text = declarations(p)
                require(not b.engine.Grade(p).policy(text),'Invalid state declaration')
                meta = {k:s[k] for k in ('task','kind','spec','verifier')}
                meta.update(origin='declarations',initial=fingerprint(text))
                slot = dict(s,**meta,arm='declarations',condition=v.api.digest(meta))
                i = dict(item,key=slot['condition'],config=configuration(slot,item['file']))
                rows.append((i,slot,SimpleNamespace(c=p,bank=b,start=text)))
        require(len(rows)==len({r[1]['task'] for r in rows})==24,'Wrong study size')
        return rows

    def catalog(self):
        yield from self.items

    def bind(self,slot,root,prefix=None):
        match = {k:z for k,z in slot.items() if k!='trial'}
        _,s,p = next((r for r in self.items if r[1]==match),(None,None,None))
        require(s is not None,'Unregistered declaration profile')
        g = p.bank.engine.Grade(p.c,prefix)
        require(v.api.digest(g.files)==s['verifier'] and fingerprint(p.c.spec())==s['spec']
                and fingerprint(p.start)==s['initial'],'Changed scoring condition')
        root.mkdir(parents=True)
        files = {k:root/k for k in ('spec.md','target.sv')}
        files['spec.md'].write_bytes(p.c.spec().encode())
        files['target.sv'].write_bytes(p.start.encode())
        return dict(task_id=s['task'],deliverable='target.sv'),files,g,type(g).replay


DECLARATIONS = DeclarationBank()


def aligned():
    panels = {}
    for b in (*SOURCES,DECLARATIONS):
        for i,s,p in b.catalog():
            if s['origin'] not in ('scaffold','design','declarations') or getattr(p,'observer',False):
                continue
            cols = panels.setdefault(s['task'],{})
            require(s['origin'] not in cols,'Ambiguous starting point')
            cols[s['origin']] = i,s
    for task,cols in sorted(panels.items()):
        require(set(cols)=={'design','scaffold','declarations'},'Incomplete comparison')
        for field in ('bank','task','kind','spec','verifier','feedback','limits'):
            require(len({v.api.digest(s[field]) for _,s in cols.values()})==1,'Unmatched '+field)
        require(len({s['initial'] for i,s in cols.values()})==3,'Duplicate starts')
        yield task,{k:i['config'] for k,(i,s) in cols.items()}
