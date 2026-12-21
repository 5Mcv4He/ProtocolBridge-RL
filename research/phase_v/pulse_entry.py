"""Frozen compact calibration. Keep disjoint PWM controls off the development queue."""
from dataclasses import asdict
from .text_bank import TextBank,configuration,fingerprint,v
from . import compact
from .channels import main


class PulseBank(TextBank):
    def catalog(self):
        self.audit()
        verifier = v.api.digest(self.engine.Grade.identity())
        for p,k,role in self.engine.d.enroll():
            if role=='independent_rule':
                continue
            meta = dict(task=p.name,kind=p.family,origin=k,spec=fingerprint(p.spec()),
                        initial=fingerprint(compact.d.source(p,k)),verifier=verifier)
            slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([self.opened,self.industrial]),
                        feedback='category',arm=role,limits=asdict(v.Limits(3,False,actions=16,requests=16)))
            yield dict(file=self.filename,config=configuration(slot,self.filename),family=p.family,
                       activity=self.job,key=slot['condition'],runtime='direct'),slot,p


PULSE = PulseBank(compact,'compact',
                  '4cc498277307c1c6b509fc80e10716cdddcb8ff7d3c19dfc111008b8e53dedc4',
                  'edd121a047929fba38692306f20df1a90d66eb702e9a133b6e94b5159c39c90c',
                  'target.sv','control_repair')


if __name__=='__main__':
    main(PULSE)
