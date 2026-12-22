"""Versioned diagnostic tasks from false negatives during monitor reset."""
from argparse import ArgumentParser
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from random import Random
from types import SimpleNamespace
import json
import re

from research.phase_iv6.coverage import digest,require,freeze
from . import alarm_probe as probe,paired_audit,review_results as study,semantics,consume

sim = study.rp.sim
VERSION = 'monitor-release-v1'
LEVELS = ('strict','reset','release')


@dataclass(frozen=True)
class Case:
    bank: object
    device: object
    level: str

    @property
    def payload(self):
        wide, = (name for w,name in self.device.outputs if w>1)
        return wide

    def spec(self):
        rule = dict(strict='Compare all observations on every cycle, including reset.',
                    reset='Ignore only got_PAYLOAD during reset. Compare every pin immediately on release.',
                    release='Ignore only got_PAYLOAD during reset and during the first cycle with rst=0 '
                            'after each reset. Count this cycle even if no transfer occurs.')[self.level]
        body = study.rp.prompt(self.device).split('\n',1)[1]
        return (f'Implement a scoreboard. {rule.replace("PAYLOAD",self.payload)} '
                'Always compare every other observation against the predicted device outputs, '
                'even during reset. Assert bad exactly for any unmasked mismatch. '
                'Maintain predictions using the true inputs only, including on masked cycles.\n'+body)

    def reference(self,key,mode):
        rtl = self.device.source(key)
        prefix = ''
        if mode=='release':
            prefix = 'logic recovering;\nalways_ff @(posedge clk) recovering <= rst;\n'
        cond = {'strict':"1'b1",'reset':'!rst','release':'(!rst && !recovering)'}[mode]
        terms = [f'(got_{name} != {name})' if w==1 else f'({cond} && (got_{name} != {name}))'
                 for w,name in self.device.outputs]
        eq = prefix+'assign bad = '+' || '.join(terms)+';'
        rtl,n = re.subn('assign bad = [^;]+;',eq,rtl)
        require(n==1,'Missing comparison')
        return rtl

    def material(self,stage):
        p = self.device
        steps = self.bank.engine.Grade(p).steps
        require(stage in ('public','terminal','heldout'),'Unknown schedule')
        seed,count = steps.STAGES[stage]
        seq = list(steps.drivers(p,seed,count))
        predicted = list(steps.predict(p,seq))
        require(seq[0][0] and not any(predicted[0]),'Bad idle')
        # Directed three-edge experiment. The functional oracle below separately
        # drives real traffic and arbitrary simultaneous corruptions.
        drive,want = [],[]
        idle = (0,)*len(p.inputs)
        zero = (0,)*len(p.outputs)
        for j,(w,name) in enumerate(p.outputs):
            for k in range(1 if stage=='public' else w):
                wrong = tuple(1<<k if n==j else 0 for n in range(len(zero)))
                window = LEVELS.index(self.level) if name==self.payload else 0
                for offset in range(3):
                    drive.append((int(offset==0),)+idle[1:]+wrong)
                    want.append((int(offset>=window),))
        rng = Random(seed+297)
        for noisy in (False,True):
            previous_reset = False
            for x,y in zip(seq,predicted,strict=True):
                seen = tuple(v^rng.getrandbits(w) if noisy and rng.randrange(3)==0 else v
                             for (w,_),v in zip(p.outputs,y,strict=True))
                ignore = (self.level!='strict' and x[0]) or (self.level=='release' and previous_reset)
                mismatch = any(a!=b and not (ignore and name==self.payload)
                               for a,b,(_,name) in zip(y,seen,p.outputs,strict=True))
                drive.append(tuple(x)+seen)
                want.append((int(mismatch),))
                previous_reset = bool(x[0])
        io = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
        return sim.edge_audit.separate(sim.pack(io,drive,want,seed))

    def grade(self,raw,stage,prefix):
        if self.bank.engine.Grade(self.device).policy(raw):
            return dict(reward=None,category='invalid_submission')
        obs = sim.challenge.simulate(prefix,self.material(stage),sim.ports.strip_comments(raw))
        require(obs['status'] in ('pass','counterexample','compile_error'),'Infrastructure error')
        return dict(category=obs['status'],reward=int(obs['status']=='pass'))


def subjects():
    """Same five real files under all policies, plus an independent receiver control."""
    idx = probe.history.ROOT.parent/'development/review-4.jsonl'
    trials = study.documents(idx.parent,idx,paired_audit.REVIEW,3)
    extra = False
    for (_,params,r,doc),old in zip(trials,consume.authenticated(probe.history.ROOT/'review.jsonl',
                                           paired_audit.ANSWERS),strict=True):
        _,bank,p,_,_ = params
        require(r['trial']==old['trial'],'Unrelated observation')
        if not p.observer:
            continue
        if old.get('response')=='own' and old['reward']==0:
            yield bank,p,doc['submission'],r['trial']
        if p.family=='sampled_receiver' and not extra:
            base = p.source(bank.engine.design.LEGAL[0])
            yield bank,p,base.replace('assign bad = ','assign bad = rst ? 0 : '),None
            extra = True


@lru_cache(maxsize=1)
def panel():
    cases = {}
    for bank,p,start,parent in subjects():
        for level in LEVELS:
            task = Case(bank,p,level)
            contract = p.name+'_'+level
            row = semantics.identity(task.spec(),'target.sv',start,p.family,VERSION,contract,'monitor_review',
                                     [parent] if parent else [])
            row.update(partition='diagnostic',object=p.name,rule=level)
            cases[row['problem']] = row,task,start
    require(len(cases)==18,'Lost paired draft')
    return cases


def jobs(industrial=False):
    verified = set()
    for pid,(row,task,start) in panel().items():
        p = task.device
        keys = task.bank.engine.design.LEGAL
        if row['contract'] not in verified:
            verified.add(row['contract'])
            for i,key in enumerate(keys):
                yield row,task,'legal'+str(i),task.reference(key,task.level),1
            for level in LEVELS:
                if level!=task.level:
                    yield row,task,'other_'+level,task.reference(keys[0],level),0
        if not industrial or row['parents']:
            yield row,task,'start_'+pid[:12],start,0


def validate(prefix,industrial=False):
    for row,task,control,src,expected in jobs(industrial):
        require(not task.bank.engine.Grade(task.device).policy(src),'Invalid control')
        rtl = sim.ports.strip_comments(src)
        for stage in (('terminal',) if industrial else ('public','terminal','heldout')):
            material = task.material(stage)
            obs = sim.challenge.simulate(prefix,material,rtl)
            require(obs['status']==('pass' if expected else 'counterexample'),'No functional distinction')
            yield dict(task=row['contract'],control=control,stage=stage,expect=sim.observation(obs),
                       length=material[2],bench=sim.fingerprint(material[0]),vectors=sim.fingerprint(material[1]),
                       source=sim.fingerprint(rtl),delivery=sim.fingerprint(src)),material,rtl


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('list','start','score','controls'))
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--problem')
    cli.add_argument('--src',type=Path)
    opt = cli.parse_args()
    if opt.mode=='list':
        print(freeze(opt.out,[x[0] for x in panel().values()]))
    elif opt.mode=='controls':
        require(opt.prefix,'Missing simulator')
        print(freeze(opt.out,[i for i,_,_ in validate(opt.prefix)]))
    else:
        info,task,start = panel()[opt.problem]
        if opt.mode=='start':
            opt.out.mkdir(parents=True)
            (opt.out/'spec.md').write_bytes(task.spec().encode())
            (opt.out/'target.sv').write_bytes(start.encode())
        else:
            require(opt.prefix and opt.src,'Missing simulator or candidate')
            raw = opt.src.read_bytes()
            require(len(raw)<=24000 and raw.isascii(),'Outside source limits')
            verdicts = [task.grade(raw.decode(),stage,opt.prefix) for stage in ('terminal','heldout')]
            result = dict(problem=opt.problem,source=sim.fingerprint(raw.decode()),checks=verdicts,
                          reward=verdicts[0]['reward'],version=VERSION)
            print(freeze(opt.out,[result]))
