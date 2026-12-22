"""Run review of a possibly compliant clocked design with no hints about its original policy."""
from dataclasses import asdict
from functools import cached_property
from pathlib import Path
import sys

from research.phase_iv.delivery import configuration
from research.phase_iv6.coverage import digest,read,require
from task_families.scan_shadow.verify import Grader
from . import change_review as review,consume,release,rule_pairs as rp,semantics as sem
from .channels import v

PIN = '35c1ef1e7d7a67a1123d96cadae597fb87c0596ed26a505f0548661902e8bb91'
DATA = release.DATA/'results'


def parameters():
    for bank,p,q in rp.pairs():
        if bank.stem in ('media','handoffs'):
            yield bank,p,q


class Grade(Grader):
    @staticmethod
    def identity():
        files = {k:h for b,p,q in parameters() for k,h in b.engine.Grade.identity().items()}
        for mod in (sys.modules[__name__],review,rp,review.response,rp.sim,rp.revision):
            path = Path(mod.__file__)
            files[str(path.relative_to(release.DATA.parents[1]))] = digest(path)
        return files

    def __init__(self,info,params,prefix):
        self.info,self.params,self.prefix = info,params,prefix
        _,bank,self.c,_,_ = params
        self.inner = bank.engine.Grade(self.c,prefix)
        self.files = self.identity()

    def evaluate(self,path,role):
        require(self.files==self.identity() and role in ('public','terminal','heldout'),'Grade drift')
        r = self.inner.evaluate(path,role)
        r.update(verifier=self.files,method=review.VERSION)
        if role!='public':
            actual = review.grade(self.info,self.params,path,self.prefix)
            require(actual['source']==r['source_sha256'],'Wrong submission')
            category = next((x for x in actual['checks'] if x!='pass'),'pass')
            if category not in ('invalid_submission','compile_error','pass'):
                category = 'transition_mismatch'
            r.update(category=category,reward=actual['reward'],verification_complete=actual['reward']==1,
                     review=actual)
        return r


class Bank:
    stem = 'review'
    engine = sys.modules[__name__]

    @staticmethod
    def receipts():
        return [DATA/n for n in ('change-review.jsonl','rule-pairs.jsonl','rule-response.jsonl')]

    @cached_property
    def cases(self):
        controls,panel,observed = self.receipts()
        rows = list(consume.authenticated(controls,PIN))
        bases = list(consume.authenticated(panel,rp.PIN))
        require(digest(observed)==review.PIN,'Changed history')
        needed = {t for row in rows for t in row['parents']}
        parents = {}
        for k in ('media','handoffs'):
            for path in sorted((release.DATA/'development').glob(k+'-round*/records.jsonl')):
                for doc in read(path):
                    t = doc['slot']['trial']
                    if t in needed:
                        require(t not in parents and doc['audit']['reward']==0,'Unexpected failure')
                        parents[t] = doc
        require(len(needed)==6 and needed==parents.keys(),'Unbound parents')
        verifier = v.api.digest(Grade.identity())
        cases = {}
        for row in rows:
            info = {k:z for k,z in row.items() if k!='controls'}
            t, = info['parents']
            name = info['contract']
            base = consume.single(x for x in bases if name in x['tasks'])
            bank,p,q = consume.single((b,p,q) for b,p,q in parameters() if name in (p.name,q.name))
            d = p if p.name==name else q
            text = review.PROMPT+rp.prompt(d)
            start = parents[t]['submission']
            require(info['origin']==parents[t]['slot']['task'] and info['verifier']==base['verifier']
                    and sem.key(bank.engine.Grade(d).files)==base['verifier']
                    and sem.identity(text,'target.sv',start,d.family,review.VERSION,d.name,'review',[t]).items()
                    <= info.items(),'Review mismatch')
            meta = dict(task='review_'+name,kind=d.family,origin='change_request',spec=rp.fingerprint(text),
                        initial=rp.fingerprint(start),verifier=verifier)
            slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([PIN,rp.PIN,review.PIN]),
                        parent_trial=t,feedback='category',arm='review',
                        limits=asdict(v.Limits(3,False,actions=16,requests=16)))
            key = configuration(slot,'target.sv')
            item = dict(file='target.sv',config=key,family=d.family,activity='review',
                        key=info['problem'],runtime='direct')
            cases[key] = item,slot,(info,text,start,(base,bank,d,p,q))
        require(len(cases)==12,'Incomplete maintenance panel')
        return cases

    def catalog(self):
        yield from self.cases.values()

    def bind(self,slot,root,prefix=None):
        item,s,(info,text,start,params) = self.cases[configuration(slot,'target.sv')]
        require(s=={k:z for k,z in slot.items() if k!='trial'},'Unregistered case')
        grade = Grade(info,params,prefix)
        require(v.api.digest(grade.files)==s['verifier'],'Verifier drift')
        root.mkdir(parents=True)
        files = {'spec.md':root/'spec.md','target.sv':root/'target.sv'}
        files['spec.md'].write_bytes(text.encode())
        files['target.sv'].write_bytes(start.encode())
        require(all(digest(files[f])==s[k] for f,k in [('target.sv','initial'),('spec.md','spec')]),'File drift')
        return dict(task_id=s['task'],deliverable='target.sv'),files,grade,type(grade).replay


REVIEW = Bank()
