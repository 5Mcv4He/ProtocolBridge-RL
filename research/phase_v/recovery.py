"""Restore a regressed module, with or without its earlier public failing revision."""
from dataclasses import asdict
from functools import cached_property
from pathlib import Path
from types import SimpleNamespace
import sys

from research.phase_ii.audit import require,fingerprint
from research.phase_iv.delivery import configuration
from research.phase_iv6.coverage import read,digest
from .channels import v
from task_families.scan_shadow.verify import Grader,ports,challenge
from task_families.clocked_services.score import pack
from research.phase_iii.challenges import observation

DATA = Path(__file__).resolve().parents[2]/'experiments/phase-v'
PAIR = DATA/'changed1082.jsonl'
PIN = '8909450859a3616e5b3f7c430a67edd9ebcaf748dbf2f3dda91d6b0fed952604'
CHECKS = DATA/'recovery-v2.jsonl'
GATE = 'c0eab081a73fd8eade7b1110bf3973ca7afd5dccf7d7178d6f4103182eb2be92'


def sources():
    from . import preservation
    from . import workbench
    return [workbench.BANKS[k] for k in preservation.CLOCKED]


def eligible():
    require(digest(PAIR)==PIN,'Changed revision comparison')
    selected = {r['trial']:r for r in read(PAIR) if r.get('removed_first') and r['regressed']}
    require(len(selected)==28,'Incomplete regression set')
    return selected


def parents():
    from . import preservation
    selected = eligible()
    registered = {(s['task'],s['condition']):(b,s,p) for b in sources() for i,s,p in b.catalog()}
    found = {}
    for folder in ('calibration','development'):
        for path in sorted((DATA/folder).glob('*/records.jsonl')):
            for doc in read(path):
                slot = doc['slot']
                t = slot['trial']
                if t not in selected:
                    continue
                r = selected[t]
                b,s,p = registered[slot['task'],slot['condition']]
                draft,pos = preservation.pair(doc)
                rtl = doc['submission']
                require(slot==dict(s,trial=t) and t not in found and p.name==r['task']
                        and doc['audit']['reward']==r['reward']==0 and pos==r['test_action']
                        and fingerprint(draft)==r['start'] and fingerprint(rtl)==r['source']
                        and s['spec']==fingerprint(p.spec()),'Unbound trial')
                found[t] = b,p,draft,rtl
    require(found.keys()==selected.keys(),'Missing source')
    for t in sorted(found):
        yield t,*found[t]


def supplement(p):
    if p.name=='burst_audit_elastic_abort_scoreboard_v1':
        seq = [(1,0,0,0,0,1,0,0)]*32
        return pack(p,seq,[(0,0,0,0,0)]*32,704)
    if p.name=='qualified_edge_both_clear_design_v1':
        seq = [(1,0,0,0,0,0)]+[(0,1,1,1,0,0)]*3+[(0,1,0,0,1,0)]
        return pack(p,seq,[(0,0,0,0)]*3+[(0,1,0,0),(1,0,1,1)],191)
    return None


class Grade(Grader):
    @staticmethod
    def identity():
        files = {k:h for b in sources() for k,h in b.engine.Grade.identity().items()}
        files['research/phase_v/recovery.py'] = digest(Path(__file__))
        return files

    def __init__(self,inner):
        self.inner = inner
        self.c,self.prefix,self.files = inner.c,inner.prefix,self.identity()

    def evaluate(self,path,role):
        require(self.identity()==self.files,'Changed evaluator')
        r = self.inner.evaluate(path,role)
        r.update(method='recovery-public-2',verifier=self.files)
        extra = supplement(self.c)
        if extra and role=='public' and r['reward']==1:
            result = challenge.simulate(self.prefix,extra,ports.strip_comments(path.read_bytes().decode()))
            require(result['status'] in ('pass','counterexample'),'Inconclusive regression')
            r.update(extra=observation(result),extra_vectors=fingerprint(extra[1]))
            if result['status']=='counterexample':
                r.update(reward=0,category='transition_mismatch',verification_complete=False)
        return r


class RecoveryBank:
    stem = 'recovery'
    engine = sys.modules[__name__]

    @staticmethod
    def receipts():
        from . import preservation
        return [PAIR,CHECKS,Path(preservation.__file__),*[p for b in sources() for p in b.receipts()]]

    @cached_property
    def cases(self):
        require(digest(CHECKS)==GATE,'Changed controls')
        controls = list(read(CHECKS))
        cases = {}
        for (t,b,p,draft,rtl),proof in zip(parents(),controls,strict=True):
            require(proof['trial']==t and proof['prior']==fingerprint(draft)
                    and proof['delivery']==fingerprint(rtl) and proof['public']==proof['results']==[0,0,1],
                    'Wrong reference or negative')
            for arm in ('plain','archive'):
                text = p.spec()+'\nRepair target.sv. Preserve working behavior.\n'
                if arm=='archive':
                    text += ('An earlier, also incorrect draft is available below for comparison. '
                             'Use only what fits the specification.\n'+ports.strip_comments(draft))
                meta = dict(task=p.name,kind=p.family,origin='regression_repair',spec=fingerprint(text),
                            initial=fingerprint(rtl),verifier=v.api.digest(Grade.identity()))
                slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([PIN,GATE]),
                            parent_trial=t,feedback='category',arm=arm,
                            limits=asdict(v.Limits(3,False,actions=16,requests=16)))
                key = configuration(slot,'target.sv')
                item = dict(file='target.sv',config=key,family=p.family,activity='debug',
                            key=slot['condition'],runtime='direct')
                cases[key] = item,slot,SimpleNamespace(text=text,src=rtl,c=p,bank=b)
        require(len(cases)==56,'Duplicate start')
        return cases

    def catalog(self):
        yield from self.cases.values()

    def bind(self,slot,root,prefix=None):
        item,s,case = self.cases[configuration(slot,'target.sv')]
        require(s=={k:v for k,v in slot.items() if k!='trial'},'Unregistered start')
        g = Grade(case.bank.engine.Grade(case.c,prefix))
        require(fingerprint(case.text)==s['spec'] and fingerprint(case.src)==s['initial']
                and v.api.digest(g.files)==s['verifier'],'Changed material')
        root.mkdir(parents=True)
        files = {'spec.md':root/'spec.md','target.sv':root/'target.sv'}
        files['spec.md'].write_bytes(case.text.encode())
        files['target.sv'].write_bytes(case.src.encode())
        return dict(task_id=s['task'],deliverable='target.sv'),files,g,type(g).replay


def controls(prefix):
    from tempfile import TemporaryDirectory
    for t,b,p,draft,rtl in parents():
        g = Grade(b.engine.Grade(p,prefix))
        reference = p.source(b.engine.design.LEGAL[-1])
        results,public = [],[]
        with TemporaryDirectory() as folder:
            path = Path(folder)/'target.sv'
            for src in (draft,rtl,reference):
                path.write_bytes(src.encode())
                r = g.evaluate(path,'terminal')
                require(r['category']==('pass' if src==reference else 'transition_mismatch'),
                        'Inconclusive parent')
                results.append(r['reward'])
                public.append(g.evaluate(path,'public')['reward'])
        require(results==public==[0,0,1],'Unexpected recovery target')
        yield dict(trial=t,prior=fingerprint(draft),delivery=fingerprint(rtl),
                   legal=fingerprint(reference),results=results,public=public)
