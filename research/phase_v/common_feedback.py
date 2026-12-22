"""Experimental public tests on histories where every policy in a group agrees."""
from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256

from research.phase_iv6.coverage import require,digest
from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint
from task_families.scan_shadow.verify import Grader
from . import public_selection as policy,rule_pairs as rp,semantics
from .channels import configuration,v
from .stream_audit import cohorts
from .stream_entry import STREAMS


def stream():
    for bank,p,q in rp.pairs():
        yield bank,(p,q)
    for group in cohorts():
        yield STREAMS,tuple(group)


def consensus(bank,group):
    """Cut a conflicting prefix at its first disagreement. Recompute after each reset."""
    first = group[0]
    steps = bank.engine.Grade(first).steps
    def driver(p):
        rows = (steps.drivers(p,'public') if bank.stem in ('supervisors','stream') else
                steps.drivers(p,*steps.STAGES['public']))
        return [tuple(map(int,x)) for x in rows]
    reset = (1,)+(0,)*(len(first.inputs)-1)
    require(first.inputs[0]==(1,'rst'),'Unsupported reset')
    rows,outputs,cuts = [],[],[]
    for p in group:
        pending = driver(p)
        require(pending[0][0],'Unknown initial state')
        while pending:
            predictions = [steps.predict(d,pending) for d in group]
            for i,pins in enumerate(zip(*predictions,strict=True)):
                if not all(x==pins[0] for x in pins):
                    require(i>0,'Incompatible reset')
                    cuts.append(len(rows))
                    pending = [reset]+pending[i+1:]
                    break
                rows.append(pending[i])
                outputs.append(tuple(map(int,pins[0])))
            else:
                pending = []
    require(cuts and sum(not x[0] for x in rows)>=10,'Degenerate stimulus')
    for d in group:
        require([tuple(map(int,x)) for x in steps.predict(d,rows)]==outputs,'Not common')
    return rows,outputs,cuts


def common(bank,group):
    rows,outputs,cuts = consensus(bank,group)
    # A monitor sees the same corrupted observations under every rule.
    mat = rp.sim.edge_audit.separate(rp.sim.pack(group[0],rows,outputs,229))
    key = semantics.key('common-public-v1',fingerprint(mat[0]),fingerprint(mat[1]))
    return mat,dict(group=[p.name for p in group],id=key,cycles=len(rows),
                    cuts=len(cuts),non_reset=sum(not row[0] for row in rows),samples=mat[2])


class Public(Grader):
    """Preserve terminal and held-out verification, including the current review overlay."""
    def __init__(self,inner,mat,info):
        self.inner,self.mat,self.info = inner,mat,info
        self.files = inner.files
        self.c = inner.c

    def evaluate(self,path,role):
        if role!='public':
            return self.inner.evaluate(path,role)
        require(self.files==self.inner.identity(),'Changed verifier')
        grade = getattr(self.inner,'inner',self.inner)
        text = path.read_bytes()
        pin = sha256(text).hexdigest()
        require(pin==digest(path),'Changed public file')
        base = dict(task_id=self.c.name,evaluation_role=role,source_sha256=pin,
                    method='common-public-v1',verifier=self.files,feedback_id=self.info['id'])
        if not text.isascii() or grade.policy(text.decode()):
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        rtl = policy.strip_comments(text.decode())
        r = challenge.simulate(grade.prefix,self.mat,rtl)
        require(r['status'] in ('pass','counterexample','compile_error') and digest(path)==pin,
                'Inconclusive feedback')
        success = r['status']=='pass'
        return dict(base,observation=r,reward=int(success),verification_complete=success,
                    category='transition_mismatch' if r['status']=='counterexample' else r['status'],
                    bench=fingerprint(self.mat[0]),vectors=fingerprint(self.mat[1]),emitted=fingerprint(rtl))


class Comparison:
    """Operator-side trial adapter. Keep the original and intervention IDs distinct."""
    def __init__(self,base,schedules,item,slot,p):
        self.base = base
        name = p.name if self.base is STREAMS else p[-1][2].name
        self.mat,self.info = schedules[name]
        # The terminal verifier is unchanged. Freeze the new public input identity.
        tag = 'common-public-v1-'+self.info['id']
        updated = dict(slot,feedback=tag,condition=semantics.key(slot['condition'],tag))
        trial = dict(item,config=configuration(updated,item['file']))
        self.item,self.expected,self.original = trial,updated,slot

    def bind(self,slot,root,prefix):
        require(self.expected=={k:x for k,x in slot.items() if k!='trial'},'Unbound condition')
        task,files,inner,_ = self.base.bind(self.original,root,prefix)
        grade = Public(inner,self.mat,self.info)
        return task,files,grade,type(grade).replay


def schedules():
    result = {}
    for bank,group in stream():
        mat,info = common(bank,group)
        for p in group:
            require(p.name not in result,'Unrelated policies')
            result[p.name] = mat,info
    return result


def contrast(prefix):
    current = policy.clocked_entry.qualified()
    db,_ = policy.library(policy.archive())
    aligned = schedules()
    for base in (current,STREAMS):
        for item,slot,p in base.catalog():
            if base is STREAMS:
                if slot['origin'] not in ('scaffold','shared','rewrite','compound'):
                    continue
                propose = policy.variants
            else:
                propose = lambda text: db.get(policy.interface(text),[])
            adapter = Comparison(base,aligned,item,slot,p)
            alt = adapter.item
            record = policy.run_one(adapter,alt,adapter.expected,prefix,propose,3)
            yield dict(problem=item['key'],config=item['config'],contrast=alt['config'],
                       schedule=adapter.info['id'],common=record)


def checks(prefix):
    for bank,group in stream():
        mat,info = common(bank,group)
        for p in group:
            for name in bank.engine.design.LEGAL:
                text = p.source(name)
                r = rp.sim.run(bank,p,mat,text,prefix)
                require(r['status']=='pass','Rejected a legal controller')
            broken = 'state' if bank is STREAMS else 'compound'
            code = p.source(broken)
            r = rp.sim.run(bank,p,mat,code,prefix)
            require(r['status'] in ('counterexample','pass'),'Unresolved state fault')
            yield dict(task=p.name,pair=info,control=broken,detected=r['status']=='counterexample',
                       source=fingerprint(code))


if __name__=='__main__':
    from research.phase_iv6.coverage import freeze
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['controls','compare'])
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    print(freeze(args.out,list((checks if args.action=='controls' else contrast)(args.prefix))))
