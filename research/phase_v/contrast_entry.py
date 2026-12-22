"""Expose only two public files and bind each trial to the paired design evidence."""
from dataclasses import asdict
import sys

from research.phase_iv.delivery import configuration
from .channels import main,v
from .contrast_gate import Grade,consume,design,require,jobs,observation
from .contrast_cases import identity,inspect,blind
from .text_bank import TextBank

DATA = design.rp.release.DATA/'contrast'
PINS = {
    'open':'2136e42e1651807ecd4140ac97be255cd8e51412ce654fdc23c95a25d75cadba',
    'industrial':'e3e41f5cc9b8734f1514849e465101187be092b2f2bc332b1dc4ac18fb22d3a0',
    'controls':'4f39f770a081c2b8629e35de365705f9b94998977f545de97cdc4215416cbb44',
    'heuristics':'4299ac6c4168654c1a81f2140ce111fa1cd56c6068cf4ffffc84ce4f03287b66'
}
CORE = ('finite_ahb_apb_v1','router_ownership','uart_spool')


def audit(prefix=None):
    opened,industrial,controls,heuristics = [
        consume.authenticated(DATA/(k+'.jsonl'),pin) for k,pin in PINS.items()]
    for (info,mat,rtl),old,external in zip(jobs(),opened,industrial,strict=True):
        for r in (old,external):
            require(info.items()<=r.items() and observation(r)==info['expect'],'Changed device behaviour')
        require(external['compile_exit']==external['run_exit']==0,'Incomplete industrial check')
        if prefix:
            from .contrast_gate import simulate
            simulate(mat,rtl,prefix)
    for job,row in zip(design.objects(),controls,strict=True):
        require(inspect(job,prefix)==row,'Changed positive or negative control')
    require([blind(pair) for pair in design.pairs()]==list(heuristics),'Shortcut evidence mismatch')


class Bank(TextBank):
    def receipts(self):
        return [DATA/(name+'.jsonl') for name in PINS]

    def audit(self,prefix=None,replay=False):
        if replay:
            require(prefix,'Missing simulator')
        audit(prefix if replay else None)

    def catalog(self):
        for path,pin in zip(self.receipts(),PINS.values(),strict=True):
            require(v.sha(path)==pin,'Unauthenticated controls')
        known = consume.authenticated(DATA/'controls.jsonl',PINS['controls'])
        files = Grade.identity()
        for job,r in zip(design.objects(),known,strict=True):
            require(identity(job).items()<=r.items(),'Unregistered assignment')
            if self.stem=='contrast' and (job.family not in CORE or job.mode=='reduce'):
                continue
            meta = dict(task=job.name,kind=job.family,origin=job.mode,spec=r['spec'],initial=r['initial'],
                        verifier=v.api.digest(files))
            slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest(PINS),arm=job.mode,
                        feedback='category',limits=asdict(v.Limits(2,False,actions=8,requests=8,output=2048)))
            activity = dict(locate='fault_isolation',reduce='minimization',generate='stimulus_design')[job.mode]
            yield dict(file=self.filename,config=configuration(slot,self.filename),family=job.family,
                       activity=activity,key=r['problem'],runtime='direct'),slot,job


def bank(stem):
    return Bank(sys.modules[__name__],stem,PINS['open'],PINS['industrial'],'stimulus.json','stimulus_design')


ALL = bank('contrast_all')
STUDY = bank('contrast')


if __name__=='__main__':
    main(ALL)
