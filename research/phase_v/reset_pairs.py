"""Repair the exact delivered RTL, with or without a newly generated reset witness."""
from argparse import ArgumentParser
from dataclasses import asdict
from functools import cached_property
from pathlib import Path
from types import SimpleNamespace
import sys

from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from research.phase_iv.delivery import configuration
from research.phase_iv6.coverage import read,digest,freeze
from task_families.scan_shadow.verify import Grader,ports,challenge
from .channels import v

DATA = Path(__file__).resolve().parents[2]/'experiments/phase-v'
PANEL = DATA/'reset746.jsonl'
GATE = DATA/'reset-controls.jsonl'
PIN = 'ba2812790516f1df32b2cfa8a0a677b468be9d5e08ca0329b35d2d270f046efa'
CONTROL = 'ba6be9df075263d2033ff011ebd484d6d2a91fca8cb00664c9c67e87115e49aa'


def sources():
    from . import workbench,reset_review
    return {k:workbench.BANKS[k] for k in reset_review.SOURCES}


def parents():
    from .reset_review import material
    from .edge_audit import separate
    require(digest(PANEL)==PIN,'Changed reset panel')
    wanted = {r["trial"] for r in read(PANEL) if r["probe"]["status"]=="counterexample"}
    docs = {}
    for folder in ('calibration','development'):
        for path in sorted((DATA/folder).glob('*/records.jsonl')):
            for d in read(path):
                t = d['slot']['trial']
                if t in wanted and d['audit']['reward']==0:
                    require(t not in docs,'Duplicate parent')
                    docs[t] = d
    catalog = {i['config']:(s,p) for b in sources().values() for i,s,p in b.catalog()}
    seen = set()
    for r in read(PANEL):
        probe = observation(r['probe'])
        if probe['status']!='counterexample':
            continue
        t = r['trial']
        s,p = catalog[r['config']]
        d = docs[t]
        src = d['submission']
        require(d['slot']==dict(s,trial=t) and p.name==r['task'] and p.observer==r['observer']
                and r['original']==0 and fingerprint(src)==r['source'] and t not in seen,
                'Changed parent')
        seen.add(t)
        m = material(p)
        require(r['vectors']==fingerprint(m[1]) and r['bench']==fingerprint(m[0])
                and m[2]==r['length'],'Changed public reset test')
        yield r,p,src,separate(m),probe
    require(len(seen)==60,'Incomplete enrollment')


def example(p,m,obs):
    drive = p.inputs+([(w,'got_'+k) for w,k in p.outputs] if p.observer else [])
    answer = [(1,'bad')] if p.observer else p.outputs
    i = obs['index']
    row = m[1].splitlines()[i]
    def decode(fields,bits):
        parts = []
        for width,k in fields:
            parts.append(k+'='+bits[:width])
            bits = bits[width:]
        require(not bits,'Unexpected vector width')
        return ', '.join(parts)
    n = sum(w for w,k in drive)
    require(row[n:]==obs['expected'],'Misaligned witness')
    return (f'Public reset probe, sample {i} counting from zero, reset asserted since startup. '
            'Binary values before the edge.\nDrive '+decode(drive,row[:n])+
            '\nObserved '+decode(answer,obs['actual'])+'\nRequired '+decode(answer,row[n:])+'\n')


class Grade(Grader):
    @classmethod
    def identity(cls):
        from . import reset_review,edge_audit
        paths = [Path(__file__),Path(edge_audit.__file__),Path(reset_review.__file__),Path(sys.modules[reset_review.pack.__module__].__file__)]
        files = {str(p.relative_to(DATA.parents[1])):digest(p) for p in paths}
        for b in sources().values():
            files.update(b.engine.Grade.identity())
        return files

    def __init__(self,inner,m):
        self.inner,self.m = inner,m
        self.c,self.prefix,self.files = inner.c,inner.prefix,self.identity()

    def evaluate(self,path,role):
        require(self.identity()==self.files,'Changed reset evaluator')
        result = self.inner.evaluate(path,role)
        result.update(method='reset-plus-original-1',verifier=self.files)
        if result['category'] in ('pass','transition_mismatch'):
            rtl = ports.strip_comments(path.read_bytes().decode())
            z = challenge.simulate(self.prefix,self.m,rtl)
            require(z['status'] in ('pass','counterexample'),'Unresolved reset replay')
            result.update(reset=observation(z),reset_bench=fingerprint(self.m[0]),reset_vectors=fingerprint(self.m[1]))
            if z['status']=='counterexample':
                result.update(reward=0,category='transition_mismatch',verification_complete=False)
        return result


def controls(prefix):
    banks = sources()
    seen = set()
    for r,p,src,m,probe in parents():
        b = banks[r['component']]
        grade = b.engine.Grade(p,prefix)
        example(p,m,probe)
        cases = [(r['trial'],src)]
        if p.name not in seen:
            cases.extend((k,p.source(k)) for k in b.engine.design.LEGAL)
            seen.add(p.name)
        for label,raw in cases:
            require(not grade.policy(raw),'Unexpected policy rejection')
            rtl = ports.strip_comments(raw)
            results = {}
            for role,test in [('reset',m),('terminal',grade.steps.material(p,'terminal'))]:
                z = observation(challenge.simulate(prefix,test,rtl))
                if label!=r['trial']:
                    require(z==dict(status='pass',observations=test[2]),'Rejected control')
                else:
                    require(z['status']=='counterexample' and (role!='reset' or z==probe),
                            'Negative no longer reproduced')
                results[role] = z
            yield dict(task=p.name,control=label,source=fingerprint(raw),**results)


class ResetBank:
    stem = 'reset'
    engine = sys.modules[__name__]

    @staticmethod
    def receipts():
        return [PANEL,GATE,*[p for b in sources().values() for p in b.receipts()]]

    @cached_property
    def cases(self):
        require(digest(GATE)==CONTROL,'Changed reset controls')
        approved = {r['control']:r['source'] for r in read(GATE) if r['reset']['status']=='counterexample'}
        verifier = v.api.digest(Grade.identity())
        cases = {}
        for r,p,src,m,probe in parents():
            t = r['trial']
            require(approved.pop(t)==fingerprint(src),'Missing negative')
            for arm in ('plain','witness'):
                text = p.spec()+'\nRepair the supplied module. Preserve working behavior. Public and final checks also exercise sustained reset from startup.\n'
                if arm=='witness':
                    text += example(p,m,probe)
                meta = dict(task=p.name,kind=p.family,origin='reset_repair',spec=fingerprint(text),
                            initial=fingerprint(src),verifier=verifier)
                slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([PIN,CONTROL]),
                            parent_trial=t,feedback='category',arm=arm,
                            limits=asdict(v.Limits(3,False,actions=16,requests=16)))
                item = dict(file='target.sv',config=configuration(slot,'target.sv'),family=p.family,
                            activity='debug',key=slot['condition'],runtime='direct')
                cases[item['config']] = item,slot,SimpleNamespace(c=p,text=text,src=src,m=m,name=r['component'])
        require(len(cases)==120 and not approved,'Changed reset population')
        return cases

    def catalog(self):
        yield from self.cases.values()

    def bind(self,slot,root,prefix=None):
        item,s,c = self.cases[configuration(slot,'target.sv')]
        require(s=={k:w for k,w in slot.items() if k!='trial'} and digest(GATE)==CONTROL
                and digest(PANEL)==PIN,'Unregistered repair')
        g = Grade(sources()[c.name].engine.Grade(c.c,prefix),c.m)
        require(v.api.digest(g.files)==s['verifier'] and fingerprint(c.src)==s['initial']
                and fingerprint(c.text)==s['spec'],'Changed condition')
        root.mkdir(parents=True,exist_ok=False)
        files = {'spec.md':root/'spec.md','target.sv':root/'target.sv'}
        files['spec.md'].write_bytes(c.text.encode())
        files['target.sv'].write_bytes(c.src.encode())
        return dict(task_id=s['task'],deliverable='target.sv'),files,g,Grade.replay


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path)
    a = parser.parse_args()
    print(freeze(a.out,controls(a.prefix)))
