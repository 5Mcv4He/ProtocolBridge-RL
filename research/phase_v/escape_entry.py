"""Direct diagnostic bank. Export one anonymous pair, keep control files evaluator-side."""
from dataclasses import asdict
import sys

from research.phase_iv.delivery import configuration
from .channels import main,v
from .escape_gate import control,identity,shortcuts,Grade,design,execute,jobs,observation,require
from .text_bank import TextBank

storage = design.study.DATA
PINS = dict(parents=design.PARENTS,
            controls='5025cd3402ea50cc638f65251dbf6e8a7fd0ab27532d74c2f2dba9a612540b84',
            shortcuts='3350c6aff79353c37174a9ab83e0872c1d5f2c283bd0f2c3fb5159155b5f95ad',
            industrial='8a97fb6bb99eb2a2a8d06cb60b64b1b7cc7561b3304433d83a03bd52eb1cb56f')


def evidence(key):
    return design.study.consume.authenticated(storage/(key+'.jsonl'),PINS[key])


def compare(meta,row):
    require(meta.items()<=row.items() and observation(row)==meta['expect'] and
            row['compile_exit']==row['run_exit']==0,'Changed or failed checker experiment')


class Bank(TextBank):
    def receipts(self):
        return [storage/(k+'.jsonl') for k in PINS]

    def audit(self,prefix=None,replay=False):
        panel = list(design.objects())
        require(list(evidence('shortcuts'))==list(shortcuts(panel)),'Baseline drift')
        for job,row,external,(meta,mat,rtl) in zip(panel,evidence('controls'),evidence('industrial'),
                                                   jobs(),strict=True):
            compare(meta,external)
            require(identity(job).items()<=row.items() and job.name==meta['task'],'Changed problem')
            if replay:
                execute(mat,rtl,prefix)
                require(control(job,prefix)==row,'Changed control outcome')

    def catalog(self):
        verifier = v.api.digest(Grade.identity())
        for path,pin in zip(self.receipts(),PINS.values(),strict=True):
            require(v.sha(path)==pin,'Unauthenticated probe')
        for job,row in zip(design.objects(),evidence('controls'),strict=True):
            require(identity(job).items()<=row.items(),'Changed parent binding')
            meta = dict(task=job.name,kind=job.family,origin='probe',spec=row['spec_sha256'],
                        initial=row['initial_sha256'],verifier=verifier)
            slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest(PINS),arm='probe',
                        feedback='category',limits=asdict(v.Limits(2,False,actions=8,requests=8,output=2048)))
            yield dict(file=self.filename,config=configuration(slot,self.filename),family=job.family,
                       activity=self.job,key=row['problem'],runtime='direct'),slot,job


BANK = Bank(sys.modules[__name__],'escape',PINS['controls'],PINS['industrial'],
            'stimulus.json','fault_isolation')


if __name__=='__main__':
    main(BANK)
